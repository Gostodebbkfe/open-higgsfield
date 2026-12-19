# Approval gate (validation only)

Files:
- `approval_gate.py`: validates a task and its approval together against a separately trusted execution plan.
- `test_approval_gate.py`: standard-library unit tests.
- `approval_validator.py`: validates the approval record's exact scope and time window.

Run from this directory:

```bash
python3 -m unittest -v
```

## Checks added by the gate

- Task ID, branch, and operation must match values supplied independently by the operator/reviewed plan.
- Unknown task fields are rejected, matching the task schema's strict-field policy; malformed operation/status types fail closed.
- The gate requires the task's schema-required `created_at` and non-empty `instruction` fields; it validates the ISO-8601 timestamp with timezone and enforces the 10,000-character instruction limit.
- Git metadata paths are rejected in any directory depth, case-insensitively (for example, `module/.GIT/config`).
- Wildcard path patterns and paths into Git metadata (`.git`) are rejected.
- The expected target branch must appear in a trusted allowlist supplied by the caller; the task cannot define or expand that allowlist.
- Only `write_changes` and `run_tests` are eligible for this gate. `propose_changes` is not an executable action.
- `approval_required` must be exactly true.
- The task must reference a specific approval ID, and it must match the approval record.
- Only pending or blocked-for-approval tasks are eligible for validation.
- The existing validator then checks the approval's task, branch, action, exact path set, timestamps, expiry, and 15-minute maximum lifetime.

## Security boundary

This module is a pure validation gate. It does not read GitHub, access credentials, inspect or modify the workspace, execute commands, create commits, or perform approved actions. A successful validation is not itself execution permission.

The caller must provide `expected_task_id`, `expected_branch`, `expected_action`, `expected_paths`, and `allowed_target_branches` from trusted configuration and a human-reviewed plan. Never derive the allowlist or the reviewed path set from the task's own untrusted contents.

The read-only worker remains unchanged and still rejects all non-`read_only` tasks. No write executor is connected.
