# Mission Contract | Task Contract

> This document serves as the constitution for the AI-driven development Harness.
> It defines the project objective, acceptance criteria, and the authority boundaries for Agent and Codex.

## 1. Task Name
**Name**: `Large Log Analyzer and PDF Reporter`

## 2. Task Objectives
**Objectives**:
```text
Build a local-first log analysis tool that can process a log file around 500 MB in size and generate a structured PDF report.

The tool should support selecting or uploading one log file, parsing it without loading the entire file into memory at once, extracting useful findings, and exporting a readable PDF report.

Expected report contents:
1. Basic file metadata and analysis time
2. Overall log volume statistics
3. Time range covered by the log
4. Log level distribution such as INFO/WARN/ERROR if detectable
5. Top recurring error patterns or exception signatures
6. Representative abnormal samples
7. Trend or timeline summary if timestamps are available
8. Garbled-text and decoding anomaly assessment
9. Final conclusion and suggested next actions

The first usable version may focus on common plain-text application logs and should degrade gracefully when the log format is irregular.

Every report conclusion must cite one or more log snippets as evidence. The final report must group conclusions by `Fatal`, `Serious`, and `Normal`, and sort them in that order.

The workflow must preserve intermediate artifacts so that a later rendering or validation error does not force a full rescan of the large log file.

The system should run locally on a single machine and produce the final PDF report as a downloadable or directly saved file.
```

## 3. Done Definition
| No. | Completion Criteria | Verification Method | Mandatory/Optional |
|------|--------------------|---------------------|--------------------|
| 1 | Project code is generated with no obvious syntax errors | Static code inspection / startup check | Mandatory |
| 2 | Local service or local app starts successfully | Process check and startup logs | Mandatory |
| 3 | A sample large log file can be analyzed end-to-end | Functional verification with a real or synthetic log file | Mandatory |
| 4 | The system generates a PDF report file successfully | Check output file existence and openability | Mandatory |
| 5 | The report contains summary, anomalies, error-related insights, and garbled-text assessment | Review PDF content and exported sections | Mandatory |
| 6 | Every report conclusion maps to concrete log evidence | Check evidence references in structured output and PDF | Mandatory |
| 7 | Findings are labeled and sorted by `Fatal`, `Serious`, `Normal` | Review ordering and labels in output artifacts | Mandatory |
| 8 | The implementation handles large files in a streaming or chunked way | Code and runtime behavior review | Mandatory |
| 9 | At least 3 iteration rounds are completed unless quality passes early | Check iteration history and reports | Mandatory |

## 4. Boundaries and Constraints
**Permitted Operations**:
- Agent may analyze requirements, write technical documents, construct prompts, start and stop services, inspect logs, and validate outputs
- Codex may write, modify, and refactor project code based on prompts
- Local file access is allowed for log parsing, report generation, and testing

**Prohibited Operations**:
- Agent must not directly write business code files
- Codex must not modify framework state files such as heartbeat.md and progress.md
- Do not upload user logs to external services unless explicitly approved
- Do not assume the whole 500 MB log can be loaded into memory at once
- Do not emit unsupported conclusions without evidence from the source log

## 5. Execution Cycle
| Parameter | Value |
|-----------|-------|
| Execution Frequency | Triggered as needed / iterative repair loop |
| Iteration Round Target | `3` |

## 6. Deliverable Definitions
| Deliverable | Format | Storage Location | Description |
|-------------|--------|------------------|-------------|
| Project Source Code | Code files | `/workspace/project_src/` | Complete implementation for log analysis and PDF generation |
| Technical Specification | Markdown | `/workspace/reports/tech_spec.md` | Architecture, parsing strategy, and report generation design |
| Iteration Report | Markdown | `/workspace/reports/iteration_N.md` | Validation results, issues, and repair instructions for each round |
| Evaluation Report | JSON | `/workspace/logs/eval_report.json` | Structured validation output from the harness |
| Final PDF Report | PDF | `/workspace/deliverables/` or generated output path | Final analysis report generated from the log file |
| Final Delivery Package | ZIP | `/workspace/deliverables/` | Packaged source code and documentation |
