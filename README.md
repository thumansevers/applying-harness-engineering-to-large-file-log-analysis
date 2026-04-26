# Applying Harness Engineering to Large-File Log Analysis

This repository is a case-study workspace that shows how a Harness-style engineering workflow can be applied to the problem of analyzing very large log files and producing evidence-backed PDF reports.

It contains two layers:

- `log-pdf-demo/`: the concrete implementation of a large-log analyzer and PDF reporting pipeline.
- `OpenHarness-For-Codex/`: the harness framework and workflow templates used to drive AI-assisted planning, coding, validation, and iteration.

The repository is organized for reading, understanding, and reusing the workflow rather than only for running a single script.

## What This Repository Demonstrates

- How to process large log files in a streaming way without loading the entire file into memory.
- How to separate the pipeline into explicit stages: `scan -> render -> verify`.
- How to preserve intermediate artifacts so later failures do not force a full rescan.
- How to map every conclusion in a report back to concrete evidence lines.
- How a Harness workflow can coordinate requirements, implementation, service checks, and iterative validation.

## Repository Structure

```text
testLog/
├── README.md
├── README-cn.md
├── 阅读顺序.md
├── log-pdf-demo/
│   ├── mission.md
│   ├── eval_criteria.md
│   ├── playbook.md
│   ├── reports/
│   ├── scripts/
│   └── project_src/
└── OpenHarness-For-Codex/
    ├── README.md
    ├── README-cn.md
    ├── SKILL.md
    ├── references/
    ├── scripts/
    └── templates/
```

## Recommended Reading Order

If your goal is to understand the business implementation first:

1. `log-pdf-demo/mission.md`
2. `log-pdf-demo/eval_criteria.md`
3. `log-pdf-demo/reports/tech_spec.md`
4. `log-pdf-demo/project_src/README.md`
5. `log-pdf-demo/project_src/logpdf/cli.py`
6. `log-pdf-demo/project_src/logpdf/workflow.py`
7. `log-pdf-demo/project_src/logpdf/patterns.py`
8. `log-pdf-demo/project_src/logpdf/analyzer.py`
9. `log-pdf-demo/project_src/logpdf/pdf_report.py`
10. `log-pdf-demo/project_src/logpdf/verifier.py`
11. `log-pdf-demo/project_src/tests/test_pipeline.py`

If your goal is to understand the Harness layer after that:

1. `OpenHarness-For-Codex/README.md`
2. `OpenHarness-For-Codex/references/architecture.md`
3. `OpenHarness-For-Codex/SKILL.md`
4. `OpenHarness-For-Codex/scripts/harness_boot.py`
5. `OpenHarness-For-Codex/scripts/harness_heartbeat.py`
6. `OpenHarness-For-Codex/scripts/harness_service.py`
7. `OpenHarness-For-Codex/scripts/harness_eval.py`
8. `OpenHarness-For-Codex/scripts/harness_orchestrator.py`

## Core Business Flow

The business project in `log-pdf-demo/project_src/` follows this artifact chain:

```text
input log
  -> analysis.json
  -> report.pdf
  -> verification.json
```

More concretely:

```text
scan -> analysis.json -> render -> report.pdf -> verify -> verification.json
```

This design is important because:

- scanning a huge file is the expensive step;
- rendering and verification should be retryable without rescanning;
- every stage should leave behind an artifact that can be inspected independently.

## Key Files and Their Roles

### Business Project

- `log-pdf-demo/project_src/main.py`: tiny CLI bootstrap entrypoint.
- `log-pdf-demo/project_src/logpdf/cli.py`: command dispatcher for scan, render, verify, and analyze.
- `log-pdf-demo/project_src/logpdf/workflow.py`: enforces step order through `workflow.json`.
- `log-pdf-demo/project_src/logpdf/patterns.py`: parsing rules, severity rules, timestamp parsing, signature heuristics.
- `log-pdf-demo/project_src/logpdf/analyzer.py`: the core streaming scanner that builds `analysis.json`.
- `log-pdf-demo/project_src/logpdf/pdf_report.py`: PDF renderer.
- `log-pdf-demo/project_src/logpdf/verifier.py`: machine-readable artifact verifier.
- `log-pdf-demo/project_src/tests/test_pipeline.py`: end-to-end regression tests.

### Harness Layer

- `OpenHarness-For-Codex/scripts/harness_boot.py`: initializes and inspects workspace state.
- `OpenHarness-For-Codex/scripts/harness_heartbeat.py`: maintains the state machine and progress records.
- `OpenHarness-For-Codex/scripts/harness_service.py`: installs dependencies, starts services, probes health.
- `OpenHarness-For-Codex/scripts/harness_eval.py`: performs structured external validation.
- `OpenHarness-For-Codex/scripts/harness_orchestrator.py`: coordinates the multi-round development loop.
- `OpenHarness-For-Codex/scripts/harness_cleanup.py`: keeps logs and historical records manageable.

## How to Navigate This Repository

If you only want to run the log-analysis project:

- start from `log-pdf-demo/project_src/README.md`
- then run the commands described there

If you want to study how the project was driven by a Harness workflow:

- read `OpenHarness-For-Codex/README.md`
- then compare it with the concrete workspace under `log-pdf-demo/`

## Language Versions

- English repository overview: `README.md`
- Chinese repository overview: `README-cn.md`
- Additional Chinese reading notes: `阅读顺序.md`

## Notes

- This repository intentionally keeps the generated workspace, framework layer, and implementation layer together so the development process can be read end to end.
- Generated outputs such as logs, cached results, and packaged artifacts are not the main focus of the repository homepage; the primary value is in the code, workflow, and analysis structure.
