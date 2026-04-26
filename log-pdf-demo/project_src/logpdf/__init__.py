"""Public package surface for the log-to-PDF pipeline.

The package is deliberately split by responsibility:

- `cli`: command-line orchestration
- `workflow`: persistent step gating
- `patterns`: log parsing rules and heuristics
- `analyzer`: streaming scan that produces `analysis.json`
- `pdf_report`: PDF rendering from structured analysis
- `verifier`: machine-readable validation of final artifacts
"""

__all__ = [
    "analyzer",
    "cli",
    "pdf_report",
    "patterns",
    "verifier",
    "workflow",
]
