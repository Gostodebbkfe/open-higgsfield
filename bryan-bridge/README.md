# Bryan Bridge

A GitHub-backed task relay between ChatGPT and the Arena Agent workspace.

## Status

Scaffold only. No worker, polling loop, credentials, GitHub token, or automatic code execution has been added yet.

## Safety rules

- This integration lives on `feature/bryan-bridge`; it must not modify `bryan-visual-base`.
- The existing Arena working branch remains separate. Every task must name its target branch explicitly.
- Read-only inspection may run without approval.
- Any file modification, commit, branch change, dependency installation, or command with side effects requires explicit human approval recorded in `approvals/`.
- Never store API keys, access tokens, passwords, or other secrets in this repository or task JSON.
- Never merge branches automatically.
- The worker must validate task IDs, allowed operations, target branch, and approval state before acting.
- Results must include changed paths, commit SHA (if any), test outcomes, and errors.

## Planned flow

1. ChatGPT creates a task record in `queue/pending/`.
2. An Arena-side worker claims it and records the claim.
3. The worker performs only the approved operation on the explicitly named target branch.
4. The worker writes a result record under `results/`.
5. Any proposed write or merge waits for a separate human approval.

## Current phase

Phase 1: define the repository protocol and safety boundaries. The next phase is a read-only worker prototype, followed by a manually approved write test.
