# Approval gate end-to-end dry run

This is a local, validation-only integration check. It reads the two fictional
JSON fixtures in `dry_run_fixtures/`, supplies a separate synthetic trusted
plan, and calls `approval_gate.validate_approved_task`.

## Run

From this directory:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B dry_run_e2e.py
```

Expected output includes:
- `VALIDATED` for the fictional baseline task and approval.
- `BLOCKED` for an in-memory tampered path scope.
- `NO ACTION TAKEN` and a final `PASS`.

The script uses a fixed demonstration clock (2026-12-19 12:05 UTC) so the
fixture is deterministic. Its target branch and path are deliberately synthetic.
The approval fixture is not a human approval and grants no authority.

## Safety boundary

The harness performs no GitHub calls, filesystem writes, commits, branch changes,
credential access, shell execution, or approved actions. It does not connect to
the read-only worker or any write executor. A successful result proves only
that the fixture pair passes validation under the embedded synthetic plan.
