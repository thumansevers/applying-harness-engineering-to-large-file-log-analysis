"""PDF rendering for the structured log analysis artifact.

The renderer is intentionally one-way: it consumes `analysis.json` and never
touches the raw log file again. This keeps retries cheap and preserves the
project's explicit scan -> render -> verify separation.
"""

from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle


def _styles():
    """Create the small set of paragraph styles used throughout the report."""
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            alignment=TA_LEFT,
            spaceAfter=10,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionHeading",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=16,
            spaceBefore=10,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="Body",
            parent=styles["BodyText"],
            fontName="Helvetica",
            fontSize=9.3,
            leading=12.6,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="CodeBlock",
            parent=styles["Code"],
            fontName="Courier",
            fontSize=7.8,
            leading=9.2,
        )
    )
    return styles


def _severity_color(priority: str):
    """Map finding severity to a consistent display color."""
    return {
        "Fatal": colors.HexColor("#B91C1C"),
        "Serious": colors.HexColor("#C2410C"),
        "Normal": colors.HexColor("#1D4ED8"),
    }.get(priority, colors.black)


def _summary_table(data, col_widths=None):
    """Build a lightly styled table for repeated report sections."""
    table = Table(data, colWidths=col_widths or [48 * mm, 112 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E5E7EB")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                ("LEADING", (0, 0), (-1, -1), 10.2),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def _ascii_visible(text: str) -> str:
    """Make non-ASCII bytes visibly escapable for robust PDF text extraction."""
    return text.encode("ascii", "backslashreplace").decode("ascii")


def _paragraph(text: str, styles, style_name: str = "Body") -> Paragraph:
    """Create a Paragraph while escaping content for ReportLab XML parsing."""
    return Paragraph(escape(_ascii_visible(text)), styles[style_name])


def _preformatted(text: str, styles) -> Preformatted:
    """Render multi-line evidence snippets as fixed-width blocks."""
    return Preformatted(_ascii_visible(text), styles["CodeBlock"])


def build_pdf(analysis: dict | str | Path, pdf_path: str | Path) -> Path:
    """Render a full PDF report from an analysis dictionary or JSON path."""
    if not isinstance(analysis, dict):
        analysis = json.loads(Path(analysis).read_text(encoding="utf-8"))

    pdf_path = Path(pdf_path).resolve()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    styles = _styles()
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    # ReportLab builds the document from an ordered list of flowables.
    story = []

    story.append(Paragraph("Large Log Analysis Report", styles["ReportTitle"]))
    story.append(_paragraph(f"Source file: {analysis['input']['name']}", styles))
    story.append(_paragraph(f"Generated at: {analysis['generated_at']}", styles))
    story.append(Spacer(1, 5))

    scan = analysis["scan"]
    metadata_rows = [
        ["Field", "Value"],
        ["Input path", _ascii_visible(analysis["input"]["path"])],
        ["File size", f"{analysis['input']['size_mb']} MB ({analysis['input']['size_bytes']} bytes)"],
        ["Encoding", scan["encoding"]],
        ["Lines scanned", str(scan["lines_scanned"])],
        ["First timestamp", scan["first_timestamp"] or "not detected"],
        ["Last timestamp", scan["last_timestamp"] or "not detected"],
        ["Timestamp year inferred", "yes" if scan.get("timestamp_year_inferred") else "no"],
        ["Timestamp regressions", str(scan.get("timestamp_regressions", 0))],
        ["Decode anomalies", str(scan.get("decode_issue_count", 0))],
    ]
    story.append(Paragraph("Scan Summary", styles["SectionHeading"]))
    story.append(_summary_table(metadata_rows))
    story.append(Spacer(1, 8))

    severity_rows = [["Severity", "Finding groups", "Matched lines"]]
    for level in ("Fatal", "Serious", "Normal"):
        summary = analysis["severity_summary"].get(level, {})
        severity_rows.append([level, str(summary.get("finding_count", 0)), str(summary.get("matched_lines", 0))])
    story.append(Paragraph("Severity Summary", styles["SectionHeading"]))
    story.append(_summary_table(severity_rows, col_widths=[35 * mm, 45 * mm, 70 * mm]))
    story.append(Spacer(1, 8))

    level_counts = scan.get("level_counts", {})
    if level_counts:
        level_rows = [["Log level", "Count"]] + [[level, str(count)] for level, count in sorted(level_counts.items())]
        story.append(Paragraph("Detected Log Levels", styles["SectionHeading"]))
        story.append(_summary_table(level_rows))
        story.append(Spacer(1, 8))

    story.append(Paragraph("Top Findings", styles["SectionHeading"]))
    if analysis["findings"]:
        for index, finding in enumerate(analysis["findings"], start=1):
            color = _severity_color(finding["priority"])
            title_html = (
                f"<font color='{color.hexval()}'><b>{index}. [{escape(finding['priority'])}] "
                f"{escape(_ascii_visible(finding['title']))}</b></font>"
            )
            story.append(Paragraph(title_html, styles["Body"]))
            story.append(_paragraph(f"Matched lines: {finding['count']}", styles))
            span = f"line {finding.get('first_line', '-')} -> {finding.get('last_line', '-')}"
            if finding.get("first_timestamp") or finding.get("last_timestamp"):
                span += f" | {finding.get('first_timestamp') or 'n/a'} -> {finding.get('last_timestamp') or 'n/a'}"
            story.append(_paragraph(f"Observed span: {span}", styles))
            story.append(_paragraph(f"Finding: {finding['summary']}", styles))
            story.append(_paragraph(f"Priority basis: {finding['priority_basis']}", styles))
            signature_refs = ", ".join(finding.get("signature_refs", [])) or "none"
            story.append(_paragraph(f"Related signature refs: {signature_refs}", styles))
            evidence_refs = ", ".join(finding["evidence_refs"]) if finding["evidence_refs"] else "none"
            story.append(_paragraph(f"Evidence refs: {evidence_refs}", styles))
            story.append(Spacer(1, 4))
    else:
        story.append(_paragraph("No strong issue clusters were detected in the scanned log.", styles))

    # Evidence gets its own section so every high-level conclusion can be
    # manually audited back to concrete source lines.
    story.append(PageBreak())
    story.append(Paragraph("Evidence Mapping", styles["SectionHeading"]))
    if analysis["evidence"]:
        for evidence in analysis["evidence"]:
            header = f"{evidence['id']} | line {evidence['line_start']} | {evidence['label']}"
            if evidence.get("timestamp"):
                header += f" | {evidence['timestamp']}"
            story.append(_paragraph(header, styles))
            story.append(_preformatted(evidence["excerpt"], styles))
            story.append(Spacer(1, 3))
    else:
        story.append(_paragraph("No evidence items were captured.", styles))

    story.append(PageBreak())
    story.append(Paragraph("Recurring Error Signatures", styles["SectionHeading"]))
    if analysis["recurring_signatures"]:
        sig_rows = [["ID", "Priority", "Count", "Assigned finding", "Sample"]]
        for item in analysis["recurring_signatures"]:
            assigned = ", ".join(item.get("assigned_finding_ids", [])) or "-"
            sig_rows.append([item["id"], item["priority"], str(item["count"]), assigned, _ascii_visible(item["sample_line"])])
        story.append(_summary_table(sig_rows, col_widths=[15 * mm, 20 * mm, 20 * mm, 35 * mm, 70 * mm]))
    else:
        story.append(_paragraph("No recurring signatures were identified.", styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Decoding and Garbled-Text Check", styles["SectionHeading"]))
    decode_issue_count = scan.get("decode_issue_count", 0)
    if decode_issue_count:
        story.append(
            _paragraph(
                f"Decoding anomalies were detected on {decode_issue_count} lines. Review the evidence section before treating every excerpt as fully trustworthy.",
                styles,
            )
        )
    else:
        story.append(_paragraph("No obvious replacement-character or mojibake pattern was detected during scanning.", styles))

    if analysis.get("notes"):
        story.append(Paragraph("Notes and Uncertainty", styles["SectionHeading"]))
        for note in analysis["notes"]:
            story.append(_paragraph(f"- {note}", styles))

    story.append(Paragraph("Recommendations", styles["SectionHeading"]))
    for recommendation in analysis.get("recommendations", []):
        story.append(_paragraph(f"- {recommendation}", styles))

    doc.build(story)
    return pdf_path
