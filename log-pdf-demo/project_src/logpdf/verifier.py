"""Artifact verifier for `analysis.json`, `report.pdf`, and `workflow.json`.

The verifier turns the project's acceptance criteria into machine-readable
checks so a successful run can be judged objectively instead of by eyeballing
the PDF.
"""

from __future__ import annotations

import json
from pathlib import Path

from pypdf import PdfReader

from .patterns import PRIORITY_RANK

REQUIRED_SECTIONS = [
    "Large Log Analysis Report",
    "Scan Summary",
    "Severity Summary",
    "Top Findings",
    "Evidence Mapping",
    "Recurring Error Signatures",
    "Decoding and Garbled-Text Check",
]


def _extract_pdf_text(pdf_path: Path) -> str:
    """Extract concatenated text from every page for content-based checks."""
    reader = PdfReader(str(pdf_path))
    chunks = []
    for page in reader.pages:
        chunks.append(page.extract_text() or "")
    return "\n".join(chunks)


def _load_workflow(path: Path) -> dict | None:
    """Load workflow JSON if it exists; otherwise signal absence with None."""
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def verify_outputs(analysis_path: str | Path, pdf_path: str | Path, output_path: str | Path | None = None) -> dict:
    """Run all validation checks and optionally persist `verification.json`."""
    analysis_path = Path(analysis_path).resolve()
    pdf_path = Path(pdf_path).resolve()
    workflow_path = pdf_path.with_name("workflow.json")

    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    reader = PdfReader(str(pdf_path))
    pdf_pages = len(reader.pages)
    pdf_text = _extract_pdf_text(pdf_path)
    workflow = _load_workflow(workflow_path)

    checks = []
    checks.append(
        {
            "name": "PDF exists and has pages",
            "pass": pdf_path.exists() and pdf_pages > 0,
            "detail": f"pages={pdf_pages}",
        }
    )

    # A giant file that somehow reports one line usually signals an encoding or
    # newline interpretation failure, so we treat that as suspicious.
    lines_scanned = analysis.get("scan", {}).get("lines_scanned", 0)
    size_bytes = analysis.get("input", {}).get("size_bytes", 0)
    plausible_scan = not (size_bytes > 5 * 1024 * 1024 and lines_scanned <= 1)
    checks.append(
        {
            "name": "Scan result is plausible for file size",
            "pass": plausible_scan,
            "detail": f"size_bytes={size_bytes}, lines_scanned={lines_scanned}",
        }
    )

    missing_sections = [section for section in REQUIRED_SECTIONS if section not in pdf_text]
    checks.append(
        {
            "name": "Required PDF sections present",
            "pass": not missing_sections,
            "detail": "all present" if not missing_sections else f"missing: {', '.join(missing_sections)}",
        }
    )

    all_findings_have_evidence = all(item.get("evidence_refs") for item in analysis.get("findings", []))
    checks.append(
        {
            "name": "Every finding has evidence references",
            "pass": all_findings_have_evidence,
            "detail": "all findings map to evidence" if all_findings_have_evidence else "one or more findings have empty evidence refs",
        }
    )

    evidence_ids = {item["id"] for item in analysis.get("evidence", [])}
    valid_refs = all(ref in evidence_ids for item in analysis.get("findings", []) for ref in item.get("evidence_refs", []))
    checks.append(
        {
            "name": "Evidence references resolve to captured evidence",
            "pass": valid_refs,
            "detail": "all evidence refs are valid" if valid_refs else "one or more evidence refs are missing from the evidence map",
        }
    )

    priorities = [item["priority"] for item in analysis.get("findings", [])]
    ordered = priorities == sorted(priorities, key=lambda value: PRIORITY_RANK.get(value, 99))
    checks.append(
        {
            "name": "Findings sorted by severity",
            "pass": ordered,
            "detail": "severity order is correct" if ordered else f"actual order: {priorities}",
        }
    )

    suspicious_garbled = any(token in pdf_text for token in ("\ufffd", "\u951f\u65a4\u62f7", "\u8312\u9a74\u9646"))
    checks.append(
        {
            "name": "No obvious garbled text in extracted PDF content",
            "pass": not suspicious_garbled,
            "detail": "no obvious garbled pattern detected" if not suspicious_garbled else "garbled pattern detected in PDF text",
        }
    )

    # The most dominant recurring signatures should never be left orphaned.
    top_signatures = analysis.get("recurring_signatures", [])[:5]
    uncovered = [item["id"] for item in top_signatures if not item.get("assigned_finding_ids")]
    checks.append(
        {
            "name": "Top recurring signatures are covered by findings",
            "pass": not uncovered,
            "detail": "top signatures map to findings" if not uncovered else f"uncovered signatures: {', '.join(uncovered)}",
        }
    )

    fatal_present = any(item.get("priority") == "Fatal" for item in analysis.get("findings", []))
    fatal_signature_present = any(item.get("priority") == "Fatal" for item in analysis.get("recurring_signatures", []))
    checks.append(
        {
            "name": "Fatal signature coverage is consistent",
            "pass": (not fatal_signature_present) or fatal_present,
            "detail": "fatal coverage consistent" if (not fatal_signature_present) or fatal_present else "fatal signature exists but fatal findings are empty",
        }
    )

    workflow_ok = False
    workflow_detail = "workflow.json not found"
    if workflow:
        steps = workflow.get("steps", {})
        workflow_ok = (
            steps.get("scan", {}).get("status") == "completed"
            and steps.get("render", {}).get("status") == "completed"
            and steps.get("verify", {}).get("status") in {"running", "completed", "failed"}
        )
        workflow_detail = json.dumps(steps, ensure_ascii=False)
    checks.append(
        {
            "name": "Workflow preserves scan -> render -> verify chain",
            "pass": workflow_ok,
            "detail": workflow_detail,
        }
    )

    passed = all(item["pass"] for item in checks)
    report = {
        "analysis_path": str(analysis_path),
        "pdf_path": str(pdf_path),
        "workflow_path": str(workflow_path),
        "passed": passed,
        "checks": checks,
    }

    if output_path:
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    return report
