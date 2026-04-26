# Large Log Analyzer and PDF Reporter

This project scans large log files in a streaming way and produces:

- `analysis.json`: structured findings, signature coverage, and evidence mapping
- `report.pdf`: final PDF report
- `verification.json`: machine-readable validation result
- `workflow.json`: step-by-step execution state for `scan -> render -> verify`

## Quick start

From `project_src/`:

```bash
python main.py analyze path\to\large.log --output-dir output\run1
```

On Windows, use the interpreter that is available on the machine, for example:

```powershell
py -3 main.py analyze path\to\large.log --output-dir output\run1
```

## Step-by-step workflow

1. Scan the log and write structured findings:

```bash
python main.py scan path\to\large.log --output-dir output\run1
```

2. Render the PDF from the saved analysis artifact:

```bash
python main.py render output\run1\analysis.json --pdf output\run1\report.pdf
```

3. Verify the final report:

```bash
python main.py verify output\run1\analysis.json output\run1\report.pdf --output output\run1\verification.json
```

4. Resume without rescanning the large log:

```bash
python main.py analyze path\to\large.log --output-dir output\run1 --resume
```

## What the analyzer guarantees

- Reads the log line by line instead of loading the whole file into memory
- Detects likely encoding and records decode anomalies
- Parses Android `MM-DD HH:MM:SS.mmm` timestamps and infers the year when needed
- Maps every conclusion to concrete evidence snippets and line numbers
- Promotes uncovered high-frequency signatures into findings so key recurring errors are not silently omitted
- Separates findings into `Fatal`, `Serious`, and `Normal`
- Enforces the `scan -> render -> verify` order through `workflow.json`
- Preserves `analysis.json` so render or verify failures do not require a full rescan

## Output layout

```text
output/run1/
  analysis.json
  report.pdf
  verification.json
  workflow.json
```
