# Playbook | Agent Execution Script

> This document is the mandatory execution script for the Agent.
> The target is not "a plausible report". The target is a verifiable PDF report with complete evidence mapping and objective severity ordering.
> No step may be skipped. No later step may start until the previous step has produced its required artifact.

---

## Global Non-Skip Rules

1. The Agent must execute the steps in numeric order.
2. If a required artifact for the current step does not exist, the Agent must stop and repair the missing step instead of improvising.
3. The Agent must never produce a conclusion without at least one matching log snippet as evidence.
4. The Agent must never merge `Fatal`, `Serious`, and `Normal` issues into one undifferentiated list.
5. The Agent must preserve intermediate artifacts so that a failed render or verification step does not require rescanning the full large log file.
6. The Agent must treat garbled text, undecodable content, or suspicious replacement characters as first-class findings rather than ignoring them.

---

## Step 1: Requirement Lock and Technical Plan

**Required inputs**:
- `mission.md`
- `eval_criteria.md`

**Required outputs**:
- `reports/tech_spec.md`

**What the Agent must do**:

1. Read `mission.md` in full.
2. Translate the mission into a concrete implementation plan focused on:
   - streaming log ingestion
   - encoding detection and garbled-text checks
   - issue extraction and severity ranking
   - evidence mapping between conclusions and log snippets
   - PDF generation and PDF validation
   - resumable workflow artifacts
3. Write the technical plan to `reports/tech_spec.md`.

**Gate**:
- Do not move to Step 2 unless `reports/tech_spec.md` exists and explicitly describes the scan -> summarize -> render -> verify chain.

---

## Step 2: Build Initial Codex Prompt

**Required inputs**:
- `mission.md`
- `eval_criteria.md`
- `reports/tech_spec.md`

**Required outputs**:
- `logs/codex_prompt_iter0.txt`

**What the Agent must do**:

1. Build a precise Codex prompt that names every required source file and script.
2. Explicitly require:
   - large-file streaming rather than whole-file loading
   - a machine-readable intermediate analysis artifact
   - a PDF output artifact
   - a verification script that checks completeness, evidence mapping, severity order, and garbled text
3. State that no conclusion may appear in the final PDF without an evidence reference.

**Gate**:
- Do not invoke Codex until `logs/codex_prompt_iter0.txt` exists and includes the full file list and acceptance rules.

---

## Step 3: Generate or Repair Code with Codex

**Required inputs**:
- `logs/codex_prompt_iter0.txt` or `logs/codex_prompt_iterN.txt`

**Required outputs**:
- runnable code under `project_src/`

**What the Agent must do**:

1. Invoke Codex from `project_src/`.
2. Ensure the project includes:
   - a streaming scanner
   - a PDF renderer
   - a verification script
   - a README with exact usage
3. If Codex fails or produces incomplete code, revise the prompt and rerun.

**Gate**:
- Do not move to Step 4 unless `project_src/` contains the analyzer entrypoint, the PDF generation logic, and the validation logic.

---

## Step 4: Install Dependencies and Dry-Run the Tool

**Required inputs**:
- code under `project_src/`

**Required outputs**:
- dependency install log
- a successful dry run on a small sample log

**What the Agent must do**:

1. Install dependencies required for analysis and PDF generation.
2. Run the tool on a small sample log first.
3. Confirm that the run produces at least:
   - analysis JSON
   - PDF report
   - verification result
4. If the PDF render fails, fix render issues without rescanning the log if the intermediate analysis artifact is already valid.

**Gate**:
- Do not move to Step 5 until the sample run completes end-to-end.

---

## Step 5: Large-Log Verification Run

**Required inputs**:
- a real large log file

**Required outputs**:
- full analysis artifact for the large log
- PDF report for the large log
- validation output for the large log

**What the Agent must do**:

1. Run the analyzer on the provided real log file.
2. Confirm the tool can complete the scan without crashing on malformed lines or encoding anomalies.
3. Confirm the report contains:
   - metadata
   - log volume and time range
   - severity-ordered findings
   - evidence-mapped conclusions
   - garbled-text assessment
   - missing-data or uncertainty notes when the log format is irregular

**Gate**:
- Do not move to Step 6 unless the large-log run finishes and the generated PDF opens successfully.

---

## Step 6: Verification and Defect Review

**Required inputs**:
- analysis JSON
- generated PDF

**Required outputs**:
- `logs/eval_report.json`
- `reports/iteration_N.md`

**What the Agent must do**:

1. Run the verification script.
2. Check whether the PDF passes:
   - no obvious garbled text
   - all conclusions have evidence
   - severities are present and sorted
   - key errors are not omitted from the top findings
3. Write `reports/iteration_N.md` with:
   - what passed
   - what failed
   - which artifact proved it
   - whether another iteration is required

**Gate**:
- If any verification item fails, return to Step 2 or Step 3 with a repair prompt. Do not skip directly to packaging.

---

## Step 7: Final Delivery

**Required inputs**:
- passing analysis JSON
- passing PDF
- passing verification output

**Required outputs**:
- final PDF under `deliverables/`
- packaged project output

**What the Agent must do**:

1. Copy or generate the final PDF into `deliverables/`.
2. Preserve the matching analysis JSON and verification output beside the PDF when possible.
3. Mark the mission complete only after the PDF report is objectively verified.

---

## Required Artifact Chain

```text
mission.md
  -> reports/tech_spec.md
  -> logs/codex_prompt_iter0.txt
  -> project_src/ runnable code
  -> analysis.json
  -> report.pdf
  -> verification.json / eval_report.json
  -> reports/iteration_N.md
  -> deliverables/final_report.pdf
```

If any artifact in this chain is missing, the Agent must stop and repair the chain instead of jumping ahead.
