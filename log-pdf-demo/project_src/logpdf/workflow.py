"""Helpers for persisting and enforcing the pipeline execution order.

The project deliberately keeps workflow state outside Python process memory so
that interrupted runs, resume attempts, and verifier checks can all reason
about the same `workflow.json` file.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

STEP_ORDER = ("scan", "render", "verify")


class WorkflowError(RuntimeError):
    """Raised when a step is invoked before its prerequisites are complete."""
    pass


def _now() -> str:
    """Return a compact ISO timestamp for workflow bookkeeping."""
    return datetime.now().isoformat(timespec="seconds")


def load_workflow(path: Path) -> dict:
    """Load workflow state or create a default skeleton for first-time runs."""
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "created_at": _now(),
        "updated_at": _now(),
        "steps": {name: {"status": "pending"} for name in STEP_ORDER},
    }


def save_workflow(path: Path, workflow: dict) -> None:
    """Persist workflow JSON and refresh its global update timestamp."""
    workflow["updated_at"] = _now()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(workflow, ensure_ascii=False, indent=2), encoding="utf-8")


def assert_step_ready(path: Path, step: str) -> dict:
    """Ensure all previous steps are completed before `step` can start."""
    workflow = load_workflow(path)
    if step not in STEP_ORDER:
        raise WorkflowError(f"unknown workflow step: {step}")

    step_index = STEP_ORDER.index(step)
    for previous in STEP_ORDER[:step_index]:
        status = workflow["steps"].get(previous, {}).get("status")
        if status != "completed":
            raise WorkflowError(f"step `{step}` requires completed previous step `{previous}`, current status={status!r}")
    return workflow


def mark_step(path: Path, step: str, status: str, details: dict | None = None) -> dict:
    """Update a single step state while preserving prior workflow metadata."""
    workflow = load_workflow(path)
    workflow["steps"].setdefault(step, {})
    workflow["steps"][step]["status"] = status
    workflow["steps"][step]["updated_at"] = _now()
    if details:
        workflow["steps"][step].update(details)
    save_workflow(path, workflow)
    return workflow


def reset_following_steps(path: Path, step: str) -> dict:
    """Reset downstream steps after an upstream artifact is regenerated."""
    workflow = load_workflow(path)
    step_index = STEP_ORDER.index(step)
    for later in STEP_ORDER[step_index + 1 :]:
        workflow["steps"][later] = {"status": "pending", "updated_at": _now()}
    save_workflow(path, workflow)
    return workflow
