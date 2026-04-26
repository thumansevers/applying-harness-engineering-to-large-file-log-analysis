# Technical Specification | Large Log Analyzer and PDF Reporter

## Goal

Build a local-first tool inside this workspace that accepts a large log file, scans it without whole-file loading, produces structured findings with evidence mapping, renders a PDF report, and verifies the final output.

## Required chain

```text
scan -> analysis.json -> render -> report.pdf -> verify -> verification.json
```

The workflow must preserve intermediate artifacts so a render or verify failure never forces a full rescan of the large log.

## Architecture

The implementation is a Python CLI with four explicit stages:

1. `scan`
   - detect encoding from a bounded byte sample
   - stream the log line by line
   - parse Android-style and common full-date timestamps
   - extract log levels, rule-based findings, recurring signatures, and evidence snippets
   - write `analysis.json`
2. `render`
   - read `analysis.json`
   - generate `report.pdf`
3. `verify`
   - validate `analysis.json`, `report.pdf`, and `workflow.json`
   - fail on missing sections, missing evidence, severity order violations, uncovered top signatures, garbled output, or implausible scan results
4. `analyze`
   - orchestrate `scan -> render -> verify`
   - allow `--resume` only when the stored workflow and analysis fingerprint still match the same input log

## File Layout

```text
project_src/
  main.py
  requirements.txt
  logpdf/
    analyzer.py
    patterns.py
    pdf_report.py
    verifier.py
    workflow.py
    cli.py
  tests/
    fixtures/sample.log
    test_pipeline.py
scripts/
  analyze_log_to_pdf.py
  verify_log_report.py
```

## Data model

`analysis.json` stores:

- input metadata and fingerprint
- scan metadata such as encoding, line count, time range, level counts, decode anomalies, and timestamp regressions
- severity summary with both distinct finding count and matched-line count
- ordered findings with:
  - severity
  - title and objective summary
  - priority basis
  - line-span and time-span
  - evidence references
  - recurring-signature references
- recurring signatures with coverage mapping back to findings
- notes and recommendations

## Reliability rules

- The scanner must continue through malformed or noisy lines.
- The renderer must never rescan the source log.
- The verifier must reject PDFs that lack evidence mapping, severity order, or coverage of the top recurring signatures.
- `workflow.json` must enforce the `scan -> render -> verify` chain so later steps cannot silently skip earlier ones.
- Garbled-text checks are part of the standard pass criteria.
