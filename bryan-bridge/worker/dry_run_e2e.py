#!/usr/bin/env python3
"""Validation-only integration checks for the Bryan Bridge approval gate."""
from __future__ import annotations

import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from approval_gate import validate_approved_task

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "dry_run_fixtures"

# Synthetic test values only; these are not execution authority.
TRUSTED_PLAN = {
    "expected_task_id": "e2e-dry-run-only-001",
    "expected_branch": "dry-run/approval-gate-only",
    "expected_action": "write_changes",
    "expected_paths": ["example/does-not-exist.txt"],
    "allowed_target_branches": ["dry-run/approval-gate-only"],
}
FIXED_NOW = datetime(2026, 12, 19, 12, 5, tzinfo=timezone.utc)


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate(task, approval):
    return validate_approved_task(task, approval, **TRUSTED_PLAN, now=FIXED_NOW)


def main() -> int:
    try:
        task = load_json(FIXTURES / "task.json")
        approval = load_json(FIXTURES / "approval.json")
    except (OSError, json.JSONDecodeError) as exc:
        print(f"BLOCKED: fixture load failed: {exc}")
        return 2

    baseline_errors = validate(task, approval)
    if baseline_errors:
        print("FAIL: baseline fictional fixture was rejected")
        for error in baseline_errors:
            print(f"- {error}")
        return 1

    print("VALIDATED: fictional task + fictional approval passed the gate")
    print("NO ACTION TAKEN: validation only; no workspace or repository changes")

    # Each negative case changes an in-memory copy only.
    cases = []

    changed_task = copy.deepcopy(task)
    changed_task["target_branch"] = "dry-run/untrusted-branch"
    cases.append(("task branch mismatch", changed_task, copy.deepcopy(approval)))

    changed_approval = copy.deepcopy(approval)
    changed_approval["expires_at"] = "2026-12-19T12:04:00Z"
    cases.append(("expired approval", copy.deepcopy(task), changed_approval))

    changed_approval = copy.deepcopy(approval)
    changed_approval["approved_paths"] = ["../outside.txt"]
    cases.append(("path traversal", copy.deepcopy(task), changed_approval))

    changed_task = copy.deepcopy(task)
    changed_task["approval_id"] = "different-approval-001"
    cases.append(("approval ID mismatch", changed_task, copy.deepcopy(approval)))

    changed_task = copy.deepcopy(task)
    changed_task["status"] = "claimed"
    cases.append(("ineligible task status", changed_task, copy.deepcopy(approval)))

    changed_task = copy.deepcopy(task)
    changed_task["unexpected_instruction"] = "must be rejected"
    cases.append(("unknown task field", changed_task, copy.deepcopy(approval)))

    for label, case_task, case_approval in cases:
        errors = validate(case_task, case_approval)
        if not errors:
            print(f"FAIL: {label} unexpectedly passed")
            return 1
        print(f"BLOCKED: {label} rejected as expected")

    print(f"PASS: baseline accepted; {len(cases)} negative cases blocked; no action executed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
