"""Regression tests for the end-to-end log analysis pipeline.

These tests are intentionally integration-heavy because the most important
property of the project is the artifact chain, not any single helper function.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from logpdf.patterns import parse_timestamp


ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "main.py"
FIXTURE = ROOT / "tests" / "fixtures" / "sample.log"


class PipelineTests(unittest.TestCase):
    def test_end_to_end_pipeline(self):
        """The happy path should produce all artifacts and pass verification."""
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "run"
            result = subprocess.run(
                [sys.executable, str(MAIN), "analyze", str(FIXTURE), "--output-dir", str(output_dir)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + "\n" + result.stderr)

            analysis_path = output_dir / "analysis.json"
            pdf_path = output_dir / "report.pdf"
            verification_path = output_dir / "verification.json"
            workflow_path = output_dir / "workflow.json"

            self.assertTrue(analysis_path.exists())
            self.assertTrue(pdf_path.exists())
            self.assertTrue(verification_path.exists())
            self.assertTrue(workflow_path.exists())

            analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
            verification = json.loads(verification_path.read_text(encoding="utf-8"))
            workflow = json.loads(workflow_path.read_text(encoding="utf-8"))

            self.assertGreaterEqual(analysis["scan"]["lines_scanned"], 10)
            self.assertTrue(analysis["findings"])
            self.assertTrue(all(item["evidence_refs"] for item in analysis["findings"]))
            self.assertEqual(workflow["steps"]["scan"]["status"], "completed")
            self.assertEqual(workflow["steps"]["render"]["status"], "completed")
            self.assertEqual(workflow["steps"]["verify"]["status"], "completed")
            self.assertTrue(verification["passed"])

    def test_resume_skips_rescan(self):
        """`analyze --resume` should reuse a matching prior scan artifact."""
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "resume-run"
            first = subprocess.run(
                [sys.executable, str(MAIN), "scan", str(FIXTURE), "--output-dir", str(output_dir)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(first.returncode, 0, first.stdout + "\n" + first.stderr)

            second = subprocess.run(
                [sys.executable, str(MAIN), "analyze", str(FIXTURE), "--output-dir", str(output_dir), "--resume"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(second.returncode, 0, second.stdout + "\n" + second.stderr)
            self.assertIn('"resume": true', second.stdout.lower())

    def test_render_requires_completed_scan(self):
        """Rendering without a completed scan must fail loudly and early."""
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "guard-run"
            output_dir.mkdir(parents=True, exist_ok=True)
            analysis_path = output_dir / "analysis.json"
            analysis_path.write_text("{}", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(MAIN), "render", str(analysis_path), "--pdf", str(output_dir / "report.pdf")],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("requires completed previous step `scan`", result.stderr + result.stdout)

    def test_android_timestamp_parsing_infers_year(self):
        """Android `MM-DD ...` timestamps should inherit the provided year."""
        parsed = parse_timestamp("03-05 17:22:58.257  1102  1102 D demo: hello", default_year=2026)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.year, 2026)
        self.assertEqual(parsed.month, 3)
        self.assertEqual(parsed.day, 5)


if __name__ == "__main__":
    unittest.main()
