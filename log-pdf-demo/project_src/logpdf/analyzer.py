"""Streaming scanner that converts raw logs into structured analysis JSON.

This file does the heavy lifting of the project:

- detect a likely file encoding
- stream the log line by line
- turn raw matches into evidence and findings
- aggregate recurring signatures
- persist everything as `analysis.json`
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, deque
from datetime import datetime
from pathlib import Path

from .patterns import (
    ISSUE_RULES,
    PRIORITY_ORDER,
    PRIORITY_RANK,
    classify_signature,
    extract_level,
    format_timestamp,
    has_mojibake,
    is_error_like_line,
    normalize_signature,
    parse_timestamp,
    priority_basis,
    synthesize_signature_title,
)

MAX_SIGNATURES = 1200
MAX_RECURRING_SIGNATURES = 15
MAX_DERIVED_FINDINGS = 5


def now_str() -> str:
    """Timestamp used in generated artifacts."""
    return datetime.now().isoformat(timespec="seconds")


def display_text(text: str, limit: int = 320) -> str:
    """Sanitize raw log text before putting it into JSON or PDFs."""
    safe = text.replace("\ufffd", "[REPLACEMENT_CHAR]").replace("\x00", "[NUL]")
    safe = "".join(ch if ch.isprintable() or ch in "\t\n" else "?" for ch in safe)
    safe = safe.strip()
    if len(safe) > limit:
        return safe[: limit - 3] + "..."
    return safe


def build_input_fingerprint(log_path: Path) -> str:
    """Build a lightweight identity hash for resume safety checks."""
    stat = log_path.stat()
    payload = f"{log_path.resolve()}::{stat.st_size}::{stat.st_mtime_ns}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def detect_encoding(log_path: Path, sample_size: int = 1024 * 1024) -> dict:
    """Guess the most plausible encoding from a bounded byte sample."""
    with log_path.open("rb") as handle:
        raw = handle.read(sample_size)

    digest = hashlib.sha256(raw).hexdigest()
    raw_newline_count = raw.count(b"\n")
    null_ratio = raw.count(b"\x00") / max(1, len(raw))
    high_byte_count = sum(1 for byte in raw if byte >= 0x80)

    if raw.startswith(b"\xef\xbb\xbf"):
        return {"encoding": "utf-8-sig", "sample_sha256": digest, "sample_size": len(raw), "decode_score": 0}
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return {"encoding": "utf-16", "sample_sha256": digest, "sample_size": len(raw), "decode_score": 0}

    candidates = [
        ("utf-8", 0),
        ("utf-8-sig", 1),
        ("gb18030", 2),
        ("utf-16", 3),
        ("utf-16-le", 4),
        ("utf-16-be", 5),
        ("latin-1", 20),
    ]
    if null_ratio <= 0.05:
        candidates = [item for item in candidates if not item[0].startswith("utf-16")] + [item for item in candidates if item[0].startswith("utf-16")]

    # Score every candidate by how many replacement characters, control bytes,
    # and newline mismatches it would produce after decoding.
    best = None
    for encoding, preference_penalty in candidates:
        try:
            text = raw.decode(encoding, errors="replace")
        except Exception:
            continue

        replacement_count = text.count("\ufffd")
        bad_control_count = sum(1 for ch in text if ord(ch) < 32 and ch not in "\r\n\t")
        newline_mismatch = abs(raw_newline_count - text.count("\n"))
        latin1_penalty = 100 if encoding == "latin-1" and high_byte_count else 0
        score = replacement_count * 1000 + bad_control_count * 20 + newline_mismatch * 3 + latin1_penalty + preference_penalty
        candidate = {
            "encoding": encoding,
            "sample_sha256": digest,
            "sample_size": len(raw),
            "decode_score": score,
        }
        if best is None or candidate["decode_score"] < best["decode_score"]:
            best = candidate

    return best or {"encoding": "utf-8", "sample_sha256": digest, "sample_size": len(raw), "decode_score": 999999}


def _register_evidence(
    evidence_items: list[dict],
    line_no: int,
    excerpt: str,
    label: str,
    timestamp: str | None = None,
) -> str:
    """Append one evidence item and return its generated evidence ID."""
    evidence_id = f"E{len(evidence_items) + 1:04d}"
    evidence_items.append(
        {
            "id": evidence_id,
            "line_start": line_no,
            "line_end": line_no,
            "timestamp": timestamp,
            "label": label,
            "excerpt": display_text(excerpt, limit=520),
        }
    )
    return evidence_id


def _update_span(entry: dict, line_no: int, timestamp: str | None) -> None:
    """Track the first/last line and timestamp covered by an aggregate entry."""
    if entry.get("first_line") is None:
        entry["first_line"] = line_no
        entry["first_timestamp"] = timestamp
    entry["last_line"] = line_no
    entry["last_timestamp"] = timestamp


def _record_issue(
    issue_store: dict,
    evidence_items: list[dict],
    rule: dict,
    line_no: int,
    context: str,
    timestamp: str | None,
    max_evidence: int,
) -> None:
    """Update a rule-backed finding cluster with one newly matched line."""
    issue = issue_store.setdefault(
        rule["id"],
        {
            "id": rule["id"],
            "title": rule["title"],
            "priority": rule["priority"],
            "priority_rank": PRIORITY_RANK[rule["priority"]],
            "summary": rule["summary"],
            "count": 0,
            "evidence_refs": [],
            "signature_refs": [],
            "first_line": None,
            "last_line": None,
            "first_timestamp": None,
            "last_timestamp": None,
        },
    )
    issue["count"] += 1
    _update_span(issue, line_no, timestamp)
    if len(issue["evidence_refs"]) < max_evidence:
        evidence_id = _register_evidence(evidence_items, line_no, context, rule["title"], timestamp=timestamp)
        issue["evidence_refs"].append(evidence_id)


def _record_signature(
    signature_store: dict,
    evidence_items: list[dict],
    line_no: int,
    line: str,
    timestamp: str | None,
    max_evidence: int,
    matched_rule_ids: list[str],
) -> None:
    """Track an error-like recurring signature, even if no strict rule matches."""
    normalized = normalize_signature(line)
    if normalized not in signature_store and len(signature_store) >= MAX_SIGNATURES:
        return

    # Each signature keeps both its sample line and the IDs of rules/findings
    # already associated with it, which later helps coverage verification.
    entry = signature_store.setdefault(
        normalized,
        {
            "id": f"S{len(signature_store) + 1:04d}",
            "signature": normalized,
            "sample_line": display_text(line, limit=220),
            "priority": classify_signature(line),
            "priority_rank": PRIORITY_RANK[classify_signature(line)],
            "count": 0,
            "evidence_refs": [],
            "matched_rule_ids": set(),
            "assigned_finding_ids": set(),
            "first_line": None,
            "last_line": None,
            "first_timestamp": None,
            "last_timestamp": None,
        },
    )
    entry["count"] += 1
    _update_span(entry, line_no, timestamp)
    entry["matched_rule_ids"].update(matched_rule_ids)
    if len(entry["evidence_refs"]) < max_evidence:
        evidence_id = _register_evidence(evidence_items, line_no, line, "Recurring signature", timestamp=timestamp)
        entry["evidence_refs"].append(evidence_id)


def _derived_finding_from_signature(signature: dict) -> dict:
    """Promote an uncovered high-frequency signature into a fallback finding."""
    return {
        "id": f"derived_{signature['id'].lower()}",
        "title": synthesize_signature_title(signature["sample_line"]),
        "priority": signature["priority"],
        "priority_rank": signature["priority_rank"],
        "summary": "This high-frequency signature was promoted into a finding because it recurs often and was not covered by a more specific parser rule.",
        "priority_basis": priority_basis(signature["priority"], signature["count"]),
        "count": signature["count"],
        "evidence_refs": list(signature["evidence_refs"]),
        "signature_refs": [signature["id"]],
        "first_line": signature["first_line"],
        "last_line": signature["last_line"],
        "first_timestamp": signature["first_timestamp"],
        "last_timestamp": signature["last_timestamp"],
    }


def _build_findings(issue_store: dict, signatures_by_count: list[dict], max_derived_findings: int) -> list[dict]:
    """Merge rule-backed issues with fallback derived findings."""
    findings = list(issue_store.values())
    for finding in findings:
        related_signatures = [item for item in signatures_by_count if finding["id"] in item["matched_rule_ids"]]
        finding["signature_refs"] = [item["id"] for item in related_signatures[:5]]
        finding["priority_basis"] = priority_basis(finding["priority"], finding["count"])
        for signature in related_signatures:
            signature["assigned_finding_ids"].add(finding["id"])

    # Derived findings act as a safety net so dominant error clusters are not
    # silently omitted just because no hand-written rule covered them.
    derived_added = 0
    for signature in signatures_by_count:
        if signature["assigned_finding_ids"]:
            continue
        if signature["priority"] == "Fatal":
            minimum = 1
        elif signature["priority"] == "Serious":
            minimum = 100
        else:
            minimum = 1_000_000
        if signature["count"] < minimum:
            continue
        findings.append(_derived_finding_from_signature(signature))
        signature["assigned_finding_ids"].add(findings[-1]["id"])
        derived_added += 1
        if derived_added >= max_derived_findings:
            break

    findings.sort(key=lambda item: (item["priority_rank"], -item["count"], item["title"]))
    return findings


def _build_recommendations(findings: list[dict], scan_info: dict) -> list[str]:
    """Produce short operator-facing next steps from the final findings set."""
    recommendations: list[str] = []
    finding_ids = {item["id"] for item in findings}

    if "hardware_bus_failure" in finding_ids:
        recommendations.append(
            "Inspect the `twi4` / device `0x4c` path first, because the same timeout and transfer-failure cluster persists across the capture and is still present near the end."
        )
    if "binder_remote_failure" in finding_ids:
        recommendations.append(
            "Correlate the Binder failures with the camera or back-car service lifecycle; `FAILED BINDER TRANSACTION` and `DeadObjectException` strongly suggest a dependent process is unavailable."
        )
    if "network_authorization_blocked" in finding_ids:
        recommendations.append(
            "Validate the device's network and authorization state before treating cloud-facing errors as application-only regressions."
        )
    if scan_info.get("timestamp_regressions", 0):
        recommendations.append(
            "Do not assume the file is strictly chronological; the scanner detected out-of-order timestamps, so root-cause analysis should use the evidence line numbers and signature counts together."
        )
    if scan_info.get("decode_issue_count", 0):
        recommendations.append(
            "Review the source log encoding before deeper RCA because the scanner detected decoding anomalies or suspicious mojibake."
        )
    if not recommendations:
        recommendations.append("No dominant error cluster was found; continue with targeted review of the highest-frequency warning or error signatures.")
    return recommendations[:5]


def scan_log(log_path: str | Path, output_dir: str | Path, max_evidence: int = 4) -> dict:
    """Stream the log, aggregate findings, and write `analysis.json`."""
    log_path = Path(log_path).resolve()
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    # Android-style timestamps omit the year. The scanner infers it from the
    # file modification time and records that assumption in the output notes.
    default_year = datetime.fromtimestamp(log_path.stat().st_mtime).year
    encoding_info = detect_encoding(log_path)
    input_fingerprint = build_input_fingerprint(log_path)

    # These stores accumulate progressively as the streaming loop advances.
    evidence_items: list[dict] = []
    issue_store: dict = {}
    signature_store: dict = {}
    level_counts: Counter = Counter()
    severity_line_counts: Counter = Counter()
    recent_lines: deque[str] = deque(maxlen=2)

    total_lines = 0
    decode_issue_count = 0
    earliest_timestamp = None
    latest_timestamp = None
    timestamp_regressions = 0
    previous_timestamp = None
    inferred_year_used = False

    # The core scalability property of the project lives here: iterate over the
    # file line by line instead of reading the whole log into memory.
    with log_path.open("r", encoding=encoding_info["encoding"], errors="replace") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            total_lines = line_no
            line = raw_line.rstrip("\r\n")
            # Keep a tiny amount of context so evidence snippets are more useful
            # than isolated single lines when later shown in the PDF.
            context = "\n".join([*recent_lines, line]).strip() or line

            timestamp_dt = parse_timestamp(line, default_year=default_year)
            timestamp = format_timestamp(timestamp_dt)
            if timestamp_dt is not None:
                if line[:2].isdigit() and len(line) > 5 and line[2] == "-":
                    inferred_year_used = True
                if earliest_timestamp is None or timestamp_dt < earliest_timestamp:
                    earliest_timestamp = timestamp_dt
                if latest_timestamp is None or timestamp_dt > latest_timestamp:
                    latest_timestamp = timestamp_dt
                if previous_timestamp is not None and timestamp_dt < previous_timestamp:
                    timestamp_regressions += 1
                previous_timestamp = timestamp_dt

            level = extract_level(line)
            if level:
                level_counts[level] += 1

            # Decoding anomalies are captured as first-class evidence because
            # downstream readers need to know when the source text is shaky.
            if has_mojibake(line):
                decode_issue_count += 1
                if decode_issue_count <= max_evidence:
                    _register_evidence(
                        evidence_items,
                        line_no,
                        context,
                        "Mojibake or replacement-character evidence",
                        timestamp=timestamp,
                    )

            matched_rule_ids: list[str] = []
            for rule in ISSUE_RULES:
                excluded_by = rule.get("exclude_if_matched", set())
                if excluded_by and any(rule_id in matched_rule_ids for rule_id in excluded_by):
                    continue
                if rule["regex"].search(line):
                    matched_rule_ids.append(rule["id"])
                    _record_issue(issue_store, evidence_items, rule, line_no, context, timestamp, max_evidence)
                    severity_line_counts[rule["priority"]] += 1

            # Even unmatched but suspicious lines are tracked as signatures so
            # repeated failures still surface in the final report.
            if matched_rule_ids or is_error_like_line(line):
                _record_signature(signature_store, evidence_items, line_no, line, timestamp, max_evidence, matched_rule_ids)

            recent_lines.append(line)

    # Sort recurring signatures in the same severity-first style used by
    # findings so later artifacts remain stable and easy to compare.
    signatures_by_count = sorted(
        signature_store.values(),
        key=lambda item: (item["priority_rank"], -item["count"], item["signature"]),
    )
    findings = _build_findings(issue_store, signatures_by_count, max_derived_findings=MAX_DERIVED_FINDINGS)

    recurring_signatures = []
    for signature in signatures_by_count[:MAX_RECURRING_SIGNATURES]:
        recurring_signatures.append(
            {
                "id": signature["id"],
                "signature": signature["signature"],
                "sample_line": signature["sample_line"],
                "priority": signature["priority"],
                "priority_rank": signature["priority_rank"],
                "count": signature["count"],
                "first_line": signature["first_line"],
                "last_line": signature["last_line"],
                "first_timestamp": signature["first_timestamp"],
                "last_timestamp": signature["last_timestamp"],
                "evidence_refs": list(signature["evidence_refs"]),
                "matched_rule_ids": sorted(signature["matched_rule_ids"]),
                "assigned_finding_ids": sorted(signature["assigned_finding_ids"]),
            }
        )

    # Keep both "number of findings" and "number of matched lines" because they
    # answer different questions: breadth of issue categories vs. volume.
    severity_summary = {}
    for priority in PRIORITY_ORDER:
        severity_summary[priority] = {
            "finding_count": sum(1 for item in findings if item["priority"] == priority),
            "matched_lines": severity_line_counts[priority],
        }

    # Notes explicitly record assumptions and uncertainty so the report does not
    # pretend to have certainty the raw log format does not support.
    notes: list[str] = []
    if inferred_year_used:
        notes.append(
            f"Some timestamps use `MM-DD HH:MM:SS` format without a year. The scanner inferred year `{default_year}` from the log file modification time."
        )
    if timestamp_regressions:
        notes.append(
            f"The file is not strictly chronological. The scanner observed {timestamp_regressions} timestamp regressions while reading line by line."
        )
    if not any(item["priority"] == "Fatal" for item in findings):
        notes.append(
            "No explicit fatal crash markers such as `FATAL EXCEPTION`, `fatal signal`, or `OutOfMemoryError` were found in the captured findings."
        )
    if decode_issue_count == 0:
        notes.append("No replacement-character or obvious mojibake pattern was detected in the scanned log content.")

    analysis = {
        "generated_at": now_str(),
        "input": {
            "path": str(log_path),
            "name": log_path.name,
            "size_bytes": log_path.stat().st_size,
            "size_mb": round(log_path.stat().st_size / (1024 * 1024), 2),
            "fingerprint": input_fingerprint,
            "modified_at": datetime.fromtimestamp(log_path.stat().st_mtime).isoformat(timespec="seconds"),
        },
        "scan": {
            "encoding": encoding_info["encoding"],
            "encoding_detection": encoding_info,
            "lines_scanned": total_lines,
            "first_timestamp": format_timestamp(earliest_timestamp),
            "last_timestamp": format_timestamp(latest_timestamp),
            "timestamp_year_inferred": inferred_year_used,
            "timestamp_regressions": timestamp_regressions,
            "level_counts": dict(level_counts),
            "decode_issue_count": decode_issue_count,
        },
        "severity_summary": severity_summary,
        "findings": findings,
        "recurring_signatures": recurring_signatures,
        "evidence": evidence_items,
        "notes": notes,
        "recommendations": _build_recommendations(findings, {"timestamp_regressions": timestamp_regressions, "decode_issue_count": decode_issue_count}),
    }

    # Persist the intermediate artifact so render/verify can be retried without
    # rescanning a very large source log.
    analysis_path = output_dir / "analysis.json"
    analysis_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
    return analysis
