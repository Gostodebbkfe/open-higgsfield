# Proposal-only change review

The proposal protocol allows Arena to describe suggested source changes without
applying them. A proposal is a review artifact, not an executable task.

## Files

- `../protocol/proposal.schema.json`: strict proposal record format.
- `proposal_validator.py`: pure validation against a separately trusted review plan.
- `test_proposal_validator.py`: standard-library tests.

## Validation

Run from this directory:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v test_proposal_validator.py
```

The caller must supply task ID, source branch, target branch, base commit SHA,
and allowed paths from trusted operator-reviewed context, not from the proposal.

The validator accepts only create/update suggestions, unique safe relative paths
inside the trusted allowlist, a fixed base commit, bounded text diffs, rationale,
test suggestions, and risk notes. Deletions are not supported in this phase.

## Review boundary

- A proposal never changes a file.
- A diff is untrusted text for human review; it is never applied or executed.
- Suggested tests are descriptive strings; this validator does not run them.
- No credentials, GitHub API, shell, filesystem writes, commits, branch changes,
  dependency installation, or executor are used.
- Validation means only that the proposal matches the review envelope. It is
  not approval to apply any change.
- Human review must inspect every changed path and diff, compare the base commit,
  assess risks and tests, and explicitly decide whether a separate future
  execution workflow should even be designed.
