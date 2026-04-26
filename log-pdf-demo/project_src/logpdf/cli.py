"""Command-line orchestration for the large-log analysis pipeline.

The CLI deliberately exposes the pipeline as explicit stages so that operators
can rerun only the failed step:

- `scan`   -> read raw log and persist `analysis.json`
- `render` -> convert `analysis.json` into `report.pdf`
- `verify` -> validate JSON/PDF/workflow consistency
- `analyze` -> run all three in order, with optional resume support
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .analyzer import build_input_fingerprint, scan_log
from .pdf_report import build_pdf
from .verifier import verify_outputs
from .workflow import WorkflowError, assert_step_ready, mark_step, reset_following_steps


def _load_analysis(path: Path) -> dict:
    """Load previously persisted analysis JSON as a Python dictionary."""
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_scan(args) -> int:
    """Run the streaming scan step and persist its workflow metadata."""
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    workflow_path = output_dir / "workflow.json"
    log_path = Path(args.log_path).resolve()
    fingerprint = build_input_fingerprint(log_path)

    # Mark scan as running first so an interrupted execution still leaves a
    # truthful state trail in `workflow.json`.
    mark_step(
        workflow_path,
        "scan",
        "running",
        {"input_log": str(log_path), "input_fingerprint": fingerprint},
    )
    # A new scan invalidates anything rendered or verified from older analysis.
    reset_following_steps(workflow_path, "scan")
    analysis = scan_log(log_path, output_dir)
    mark_step(
        workflow_path,
        "scan",
        "completed",
        {
            "input_log": str(log_path),
            "input_fingerprint": analysis["input"]["fingerprint"],
            "analysis_path": str(output_dir / "analysis.json"),
        },
    )
    print(
        json.dumps(
            {
                "analysis_path": str(output_dir / "analysis.json"),
                "lines_scanned": analysis["scan"]["lines_scanned"],
                "input_fingerprint": analysis["input"]["fingerprint"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_render(args) -> int:
    """Render a PDF only after a completed scan artifact is available."""
    analysis_path = Path(args.analysis_json).resolve()
    pdf_path = Path(args.pdf).resolve()
    workflow_path = pdf_path.parent / "workflow.json"
    if not analysis_path.exists():
        raise SystemExit(f"analysis artifact not found: {analysis_path}")

    try:
        assert_step_ready(workflow_path, "render")
    except WorkflowError as exc:
        raise SystemExit(str(exc)) from exc

    mark_step(workflow_path, "render", "running", {"analysis_path": str(analysis_path)})
    build_pdf(analysis_path, pdf_path)
    # Re-rendering means any previous verification result must be discarded.
    reset_following_steps(workflow_path, "render")
    mark_step(workflow_path, "render", "completed", {"pdf_path": str(pdf_path)})
    print(json.dumps({"pdf_path": str(pdf_path)}, ensure_ascii=False, indent=2))
    return 0


def cmd_verify(args) -> int:
    """Validate the structured analysis, rendered PDF, and workflow chain."""
    analysis_path = Path(args.analysis_json).resolve()
    pdf_path = Path(args.pdf).resolve()
    output_path = Path(args.output).resolve() if args.output else pdf_path.with_name("verification.json")
    workflow_path = output_path.parent / "workflow.json"
    if not analysis_path.exists():
        raise SystemExit(f"analysis artifact not found: {analysis_path}")
    if not pdf_path.exists():
        raise SystemExit(f"pdf artifact not found: {pdf_path}")

    try:
        assert_step_ready(workflow_path, "verify")
    except WorkflowError as exc:
        raise SystemExit(str(exc)) from exc

    mark_step(
        workflow_path,
        "verify",
        "running",
        {"analysis_path": str(analysis_path), "pdf_path": str(pdf_path)},
    )
    report = verify_outputs(analysis_path, pdf_path, output_path)
    mark_step(
        workflow_path,
        "verify",
        "completed" if report["passed"] else "failed",
        {"verification_path": str(output_path)},
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


def cmd_analyze(args) -> int:
    """Run scan, render, and verify as one resumable end-to-end command."""
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    workflow_path = output_dir / "workflow.json"
    analysis_path = output_dir / "analysis.json"
    pdf_path = output_dir / "report.pdf"
    verification_path = output_dir / "verification.json"
    log_path = Path(args.log_path).resolve()
    fingerprint = build_input_fingerprint(log_path)

    # Resume is intentionally conservative: we only skip the expensive scan if
    # both the workflow record and the saved analysis fingerprint still point
    # to the same source log.
    reuse_analysis = False
    if args.resume and analysis_path.exists():
        workflow = json.loads(workflow_path.read_text(encoding="utf-8")) if workflow_path.exists() else {}
        scan_step = workflow.get("steps", {}).get("scan", {})
        if scan_step.get("status") == "completed" and scan_step.get("input_fingerprint") == fingerprint:
            analysis = _load_analysis(analysis_path)
            if analysis.get("input", {}).get("fingerprint") == fingerprint:
                reuse_analysis = True

    if reuse_analysis:
        print(json.dumps({"resume": True, "analysis_path": str(analysis_path)}, ensure_ascii=False, indent=2))
    else:
        # Reuse the same scan implementation to keep the single-step and
        # end-to-end behaviors perfectly aligned.
        cmd_scan(argparse.Namespace(log_path=str(log_path), output_dir=str(output_dir)))

    cmd_render(argparse.Namespace(analysis_json=str(analysis_path), pdf=str(pdf_path)))
    return cmd_verify(
        argparse.Namespace(
            analysis_json=str(analysis_path),
            pdf=str(pdf_path),
            output=str(verification_path),
        )
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI parser and register all subcommands."""
    parser = argparse.ArgumentParser(description="Large log analyzer and PDF reporter")
    sub = parser.add_subparsers(dest="command")

    scan = sub.add_parser("scan", help="Scan a log file and write analysis.json")
    scan.add_argument("log_path")
    scan.add_argument("--output-dir", required=True)
    scan.set_defaults(func=cmd_scan)

    render = sub.add_parser("render", help="Render a PDF from analysis.json")
    render.add_argument("analysis_json")
    render.add_argument("--pdf", required=True)
    render.set_defaults(func=cmd_render)

    verify = sub.add_parser("verify", help="Verify analysis.json and report.pdf")
    verify.add_argument("analysis_json")
    verify.add_argument("pdf")
    verify.add_argument("--output", default="")
    verify.set_defaults(func=cmd_verify)

    analyze = sub.add_parser("analyze", help="Run scan, render, and verify in order")
    analyze.add_argument("log_path")
    analyze.add_argument("--output-dir", required=True)
    analyze.add_argument("--resume", action="store_true")
    analyze.set_defaults(func=cmd_analyze)

    return parser


def main() -> int:
    """CLI entrypoint used by both `python main.py` and wrapper scripts."""
    parser = build_parser()
    args = parser.parse_args()
    if not hasattr(args, "func"):
        parser.print_help()
        return 1
    return args.func(args)
