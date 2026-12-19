# Read-only worker prototype

Run from any Python 3 environment with network access:

```bash
python3 bryan-bridge/worker/read_only_worker.py
```

This performs one read-only poll of the public GitHub queue and exits.

Optional repeated polling:

```bash
python3 bryan-bridge/worker/read_only_worker.py --interval 30
```

Stop repeated polling with Ctrl+C.

## Safety limits

- Uses Python standard library only.
- Reads only `bryan-bridge/queue/pending` on `feature/bryan-bridge`.
- Accepts only tasks whose operation is `read_only`.
- Requires `approval_required: true` as an explicit safety marker.
- Rejects other operation types.
- Does not execute task instructions.
- Does not write to GitHub or the local workspace.
- Does not access Arena API keys or GitHub credentials.

This is a connectivity/protocol prototype, not an executor and not connected
automatically to ChatGPT.

## Approval validation

`approval_validator.py` validates narrowly scoped approvals and fails closed.
It is not wired into the read-only worker. See `APPROVAL_VALIDATOR.md`.

## Approval gate (validation only)

`approval_gate.py` binds a task to its approval and to a separately supplied
trusted execution plan and branch allowlist. It is not connected to this worker
and does not execute actions. See `APPROVAL_GATE.md`.

## Proposal-only review

`proposal_validator.py` validates review artifacts against a separately
trusted task, source branch, target branch, base commit SHA, and path allowlist.
It accepts create/update suggestions only. It never applies diffs, runs
suggested tests, accesses GitHub, or modifies files. See `PROPOSAL_REVIEW.md`.

Run its unit tests from this directory:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v test_proposal_validator.py
```

The read-only worker remains strictly read-only. A valid proposal is not
approval to apply a change. No write executor is connected.
