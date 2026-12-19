#!/usr/bin/env python3
"""End-to-end dry run for Bryan Bridge approval validation.

This harness reads fictional JSON fixtures and calls the pure approval gate.
It never writes files, accesses GitHub, runs commands, or executes approved work.
The synthetic branch/path allowlist below is test data, not execution authority.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from approval_gate import validate_approved_task

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "dry_run_fixtures"

# Deliberately synthetic values: this is not a real target branch or approval.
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
    return validate_approved_task(
        task,
        approval,
        **TRUSTED_PLAN,
        now=FIXED_NOW,
    )


def main() -> int:
    task_path = FIXTURES / "task.json"
    approval_path = FIXTURES / "approval.json"
    try:
        task = load_json(task_path)
        approval = load_json(approval_path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"BLOCKED: fixture load failed: {exc}")
        return 2

    errors = validate(task, approval)
    if errors:
        print("BLOCKED: baseline fixture rejected")
        for error in errors:
            print(f"- {error}")
        return 1

    print("VALIDATED: fictional task + fictional approval passed the gate")
    print("NO ACTION TAKEN: validation only; no workspace or repository changes")

    # Negative control: alter only the approval's path scope in memory.
    tampered = dict(approval)
    tampered["approved_paths"] = ["example/unapproved.txt"]
    negative_errors = validate(task, tampered)
    if not negative_errors:
        print("FAIL: tampered approval unexpectedly passed")
        return 1

    print("BLOCKED: tampered path scope was rejected as expected")
    for error in negative_errors:
        print(f"- {error}")
    print("PASS: dry-run end-to-end checks completed; no action was executed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
