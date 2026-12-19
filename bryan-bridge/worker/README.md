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

This is a connectivity/protocol prototype, not yet an executor and not yet connected to ChatGPT automatically.


## Approval validation

The separate `approval_validator.py` module validates narrowly scoped approvals and fails closed. It is not wired into this read-only worker. See `APPROVAL_VALIDATOR.md` and run its unit tests before any future integration.

The validator requires exact task, branch, action, and path-set matches; rejects expired or not-yet-active approvals; and caps approval lifetime at 15 minutes. It never executes work.
