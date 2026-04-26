# Evaluation Criteria | Validation Criteria

> This document defines what "good enough" means for the large-log PDF reporting mission.
> Passing requires both correct analysis behavior and a readable, evidence-backed PDF report.

## Objective Check Items

| No. | Check Item | Passing Condition | Mandatory/Optional |
|------|------------|-------------------|--------------------|
| 1 | Large File Handling | The tool completes analysis on the provided large log without loading the entire file into memory at once | Mandatory |
| 2 | Long-Chain Robustness | A failed render or verification step does not require rescanning the whole log when analysis output already exists | Mandatory |
| 3 | Strict Step Execution | The workflow preserves the required order: scan -> summarize -> render -> verify | Mandatory |
| 4 | Report Completeness | The PDF contains metadata, scan summary, severity summary, key findings, evidence mapping, and final recommendations | Mandatory |
| 5 | Garbled Text Check | The report explicitly states whether decoding anomalies or suspicious replacement characters were found | Mandatory |
| 6 | Evidence Mapping | Every conclusion in the report references at least one concrete log snippet or line range | Mandatory |
| 7 | Severity Ranking | Findings are labeled as `Fatal`, `Serious`, or `Normal` and sorted in that order | Mandatory |
| 8 | Key Error Coverage | Important recurring failures such as fatal errors, exceptions, tracebacks, OOM, auth failures, or connectivity failures are not silently omitted when present in the log | Mandatory |
| 9 | PDF Validity | The generated PDF file exists, is readable, and contains extractable or visibly legible text | Mandatory |
| 10 | Iteration Record | Each failed verification produces an iteration report that records what broke and what must be fixed next | Mandatory |

## Required Evidence Rules

1. Each report conclusion must include one or more evidence references.
2. Each evidence reference must contain:
   - a source line number or line range when available
   - a short log snippet
   - enough surrounding context to justify the conclusion
3. If the analyzer is uncertain, the report must say so explicitly instead of pretending certainty.

## Severity Rules

| Severity | Meaning | Examples |
|----------|---------|----------|
| Fatal | Likely service outage, data loss risk, or complete task failure | panic, fatal exception, crash loop, out-of-memory, unrecoverable startup failure |
| Serious | Core capability degraded or repeated business failure | timeout storms, repeated auth failures, database connection errors, frequent 5xx errors |
| Normal | Non-blocking but actionable findings | warnings, retries, noisy fallbacks, format anomalies |

## Garbled-Text Rules

The validation must fail if any of the following are true in the final PDF or the structured report output:

- replacement characters dominate excerpts
- obvious mojibake patterns are frequent
- key evidence lines are unreadable
- the report ignores an encoding anomaly that the scanner already detected

## Agent Subjective Review Dimensions

| Dimension | Judgment Criteria |
|-----------|-------------------|
| Finding Quality | Whether the top findings are genuinely useful and not generic filler |
| Evidence Fidelity | Whether the evidence snippets really support the stated conclusion |
| Ordering Quality | Whether the report puts the most damaging issues first |
| Communication Quality | Whether the PDF can be handed to an engineer or operator without extra explanation |

## Verification Levels

| Level | Condition | Agent's Next Action |
|-------|-----------|---------------------|
| A | All objective checks pass and subjective review finds no meaningful defect | Deliver the PDF and package the project |
| B | All mandatory objective checks pass but subjective polish issues remain | Optional refinement iteration |
| C | Any mandatory objective check fails | Fix the implementation and rerun verification |
| F | The same blocking defect repeats for 3 consecutive iterations | Mark as blocked and request manual intervention |
