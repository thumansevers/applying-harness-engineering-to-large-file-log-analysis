#!/usr/bin/env python3
from __future__ import annotations

"""Workspace-level wrapper for the business CLI.

This script exists so operators can work from the project workspace root
instead of manually changing into `project_src/` before every run.
"""

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Translate workspace-relative paths into the inner CLI invocation."""
    parser = argparse.ArgumentParser(description="Run the large-log-to-PDF pipeline from the workspace root")
    parser.add_argument("log_path", help="Path to the input log file")
    parser.add_argument("--output-dir", default="", help="Output directory. Defaults to deliverables/<log-name>/")
    parser.add_argument("--resume", action="store_true", help="Reuse existing analysis.json if present")
    args = parser.parse_args()

    workspace = Path(__file__).resolve().parents[1]
    project_src = workspace / "project_src"
    log_path = Path(args.log_path)
    if not log_path.is_absolute():
        log_path = (workspace / log_path).resolve()
    default_output = workspace / "deliverables" / log_path.stem
    output_dir = Path(args.output_dir).resolve() if args.output_dir else default_output

    cmd = [sys.executable, "main.py", "analyze", str(log_path), "--output-dir", str(output_dir)]
    if args.resume:
        cmd.append("--resume")

    # Run inside `project_src` so the inner entrypoint sees the expected module
    # layout and relative imports.
    return subprocess.call(cmd, cwd=str(project_src))


if __name__ == "__main__":
    raise SystemExit(main())
