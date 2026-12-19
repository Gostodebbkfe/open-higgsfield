#!/usr/bin/env python3
"""Fail-closed approval gate for Bryan Bridge; validation only, never executes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

from approval_validator import validate_approval

_ALLOWED_WRITE_OPERATIONS = {"write_changes", "run_tests"}
_ALLOWED_TASK_STATUSES = {"pending", "blocked_for_approval"}
_ALLOWED_TASK_FIELDS = {
    "task_id", "created_at", "instruction", "target_branch", "operation",
    "approval_required", "approval_id", "status",
}


def validate_approved_task(
    task: Any,
    approval: Any,
    *,
    expected_task_id: str,
    expected_branch: str,
    expected_action: str,
    expected_paths: Iterable[str],
    allowed_target_branches: Iterable[str],
    now: datetime | None = None,
) -> list[str]:
    """Validate task + approval against a separately trusted execution plan.

    The allowlist and expected plan must come from trusted local configuration
    and human review, never from the task or approval documents themselves.
    This function performs no I/O, Git operations, filesystem writes, or actions.
    """
    errors: list[str] = []
    if not isinstance(task, dict):
        return ["task: missing or not a JSON object"]

    required = {
        "task_id", "created_at", "instruction", "target_branch",
        "operation", "approval_required",
    }
    missing = sorted(required - set(task))
    extra = sorted(set(task) - _ALLOWED_TASK_FIELDS)
    if missing:
        errors.append("task: missing required fields: " + ", ".join(missing))
    if extra:
        errors.append("task: unexpected fields: " + ", ".join(extra))
    if missing or extra:
        return errors

    created_at = task.get("created_at")
    if not isinstance(created_at, str) or not created_at.strip():
        errors.append("created_at: missing or invalid timestamp")
    else:
        normalized_created_at = created_at[:-1] + "+00:00" if created_at.endswith("Z") else created_at
        try:
            parsed_created_at = datetime.fromisoformat(normalized_created_at)
            if parsed_created_at.tzinfo is None or parsed_created_at.utcoffset() is None:
                errors.append("created_at: timezone is required")
        except ValueError:
            errors.append("created_at: invalid ISO-8601 timestamp")
    instruction = task.get("instruction")
    if not isinstance(instruction, str) or not instruction.strip():
        errors.append("instruction: missing or invalid text")
    elif len(instruction) > 10000:
        errors.append("instruction: exceeds the 10000-character schema limit")
    if task.get("task_id") != expected_task_id:
        errors.append("task_id: does not match the trusted execution plan")
    if task.get("target_branch") != expected_branch:
        errors.append("target_branch: does not match the trusted execution plan")

    try:
        allowed = set(allowed_target_branches)
    except TypeError:
        allowed = set()
        errors.append("allowed_target_branches: invalid allowlist")
    if not allowed or expected_branch not in allowed:
        errors.append("target_branch: not present in the trusted branch allowlist")

    if not isinstance(task.get("operation"), str) or task.get("operation") not in _ALLOWED_WRITE_OPERATIONS:
        errors.append("operation: only write_changes or run_tests can pass this gate")
    if task.get("operation") != expected_action:
        errors.append("operation: does not match the trusted approved action")
    if expected_action not in _ALLOWED_WRITE_OPERATIONS:
        errors.append("expected_action: unsupported operation")
    if task.get("approval_required") is not True:
        errors.append("approval_required: must be true")

    task_approval_id = task.get("approval_id")
    if not isinstance(task_approval_id, str) or not task_approval_id.strip():
        errors.append("approval_id: task must reference a specific approval")
    elif not isinstance(approval, dict) or task_approval_id != approval.get("approval_id"):
        errors.append("approval_id: task and approval identifiers do not match")

    status = task.get("status", "pending")
    if not isinstance(status, str) or status not in _ALLOWED_TASK_STATUSES:
        errors.append("status: task is not in a state eligible for approval validation")

    if errors:
        return errors

    errors.extend(
        validate_approval(
            approval,
            task_id=expected_task_id,
            target_branch=expected_branch,
            action=expected_action,
            requested_paths=expected_paths,
            now=now,
        )
    )
    return errors


def approved_task_is_valid(task: Any, approval: Any, **kwargs: Any) -> bool:
    """Boolean wrapper; any ambiguity or validation error blocks."""
    return not validate_approved_task(task, approval, **kwargs)
