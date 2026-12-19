# Approval validator (fail-closed, read-only)

Files:
- `approval_validator.py`: pure Python validation logic.
- `test_approval_validator.py`: standard-library unit tests.

Run from this directory:

```bash
python3 -m unittest -v
```

## What is checked

- Approval object exists and contains all required fields only.
- Approval and task identifiers match the allowed format.
- Decision is exactly `approved`.
- Task ID, target branch, and action exactly match the trusted execution plan.
- Action is limited to `write_changes` or `run_tests`.
- Approved paths are safe relative paths and match the requested path set exactly (no extras, omissions, wildcards, or traversal).
- Timestamps include a timezone, approval has started, and it has not expired.
- Expiry is later than approval time and the total approval lifetime cannot exceed 15 minutes.

## Security boundary

This module only validates data. It does not read task instructions, access GitHub, access secrets, modify files, run commands, or execute approved work.

The caller must supply task ID, branch, action, and requested paths from a separately reviewed execution plan, not blindly from untrusted task text. An empty error list means only that this approval record matches those supplied values; it is not permission for this module to perform an operation. Approval lifetime is capped at 15 minutes.

The existing `read_only_worker.py` is intentionally unchanged and still rejects every non-`read_only` task. Integration into an executor requires a separate review and explicit user authorization.
