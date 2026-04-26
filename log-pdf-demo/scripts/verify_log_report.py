#!/usr/bin/env python3
from __future__ import annotations

"""Workspace-level wrapper for the verification command.

It mirrors `analyze_log_to_pdf.py`, but only forwards the verify step so saved
artifacts can be rechecked independently.
"""

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Resolve workspace-relative artifact paths and call the inner verifier."""
    parser = argparse.ArgumentParser(description="Verify analysis.json and report.pdf from the workspace root")
    parser.add_argument("analysis_json")
    parser.add_argument("pdf")
    parser.add_argument("--output", default="", help="Output verification JSON path")
    args = parser.parse_args()

    workspace = Path(__file__).resolve().parents[1]
    project_src = workspace / "project_src"
    analysis_json = Path(args.analysis_json)
    pdf = Path(args.pdf)
    if not analysis_json.is_absolute():
        analysis_json = (workspace / analysis_json).resolve()
    if not pdf.is_absolute():
        pdf = (workspace / pdf).resolve()

    cmd = [sys.executable, "main.py", "verify", str(analysis_json), str(pdf)]
    if args.output:
        output = Path(args.output)
        if not output.is_absolute():
            output = (workspace / output).resolve()
        cmd.extend(["--output", str(output)])
    # Execute from `project_src` so the same module environment is used as the
    # normal CLI entrypoint.
    return subprocess.call(cmd, cwd=str(project_src))


if __name__ == "__main__":
    raise SystemExit(main())
