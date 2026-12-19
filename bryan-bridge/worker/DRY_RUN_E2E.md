# Approval gate end-to-end dry run

This local integration check reads two fictional JSON fixtures, supplies a
separate synthetic trusted plan, and calls
`approval_gate.validate_approved_task`. It validates only; it never executes.

## Run

From this directory:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B dry_run_e2e.py
```

Expected checks:
- The baseline fictional task and approval return `VALIDATED`.
- Six in-memory negative cases return `BLOCKED`: task branch mismatch,
  expired approval, path traversal, approval ID mismatch, ineligible task
  status, and an unknown task field.
- A final `PASS` confirms the baseline and all negative cases behaved as
  expected.
- `NO ACTION TAKEN` confirms the harness is validation-only.

The fixed demonstration clock is 2026-12-19 12:05 UTC. The branch and path are
synthetic. The fixture approval is not a human approval and grants no authority.

## Safety boundary

Negative cases mutate copies in memory only. The harness performs no GitHub
calls, filesystem writes, commits, branch changes, credential access, shell
execution, or approved actions. It is not connected to the read-only worker or
any write executor. A successful run proves only that the fixtures pass or fail
validation as expected under this synthetic test plan.
