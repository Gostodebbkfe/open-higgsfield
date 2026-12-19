#!/usr/bin/env python3
"""Pure validator for review-only change proposals; never applies patches."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Iterable

_ID_RE = re.compile(r"^[A-Za-z0-9._-]{3,80}$")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_ALLOWED_TOP = {
    "proposal_id", "task_id", "source_branch", "target_branch",
    "base_commit_sha", "generated_at", "summary", "changes",
    "tests_to_run", "risks", "status",
}
_ALLOWED_CHANGE = {"path", "action", "rationale", "diff"}
_MAX_CHANGES = 25
_MAX_DIFF_CHARS = 50000


def _safe_path(path: Any) -> bool:
    if not isinstance(path, str) or not path or len(path) > 500:
        return False
    if path.startswith("/") or "\\" in path or any(ord(c) < 32 for c in path):
        return False
    if re.match(r"^[A-Za-z]:", path) or any(c in path for c in "*?[]{}"):
        return False
    parts = path.split("/")
    if not all(part not in {"", ".", ".."} for part in parts):
        return False
    if any(part.lower() == ".git" for part in parts):
        return False
    return True


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def validate_proposal(
    proposal: Any,
    *,
    expected_task_id: str,
    expected_source_branch: str,
    expected_target_branch: str,
    expected_base_commit_sha: str,
    allowed_paths: Iterable[str],
) -> list[str]:
    """Validate a proposal against an independently trusted review plan.

    This function performs no I/O, Git operations, filesystem writes, patch
    application, command execution, or network access.
    """
    if not isinstance(proposal, dict):
        return ["proposal: missing or not a JSON object"]

    errors: list[str] = []
    required = _ALLOWED_TOP
    missing = sorted(required - set(proposal))
    extra = sorted(set(proposal) - _ALLOWED_TOP)
    if missing:
        errors.append("proposal: missing fields: " + ", ".join(missing))
    if extra:
        errors.append("proposal: unexpected fields: " + ", ".join(extra))
    if missing or extra:
        return errors

    for field in ("proposal_id", "task_id"):
        value = proposal.get(field)
        if not isinstance(value, str) or not _ID_RE.fullmatch(value):
            errors.append(f"{field}: invalid identifier")

    exact_values = (
        ("task_id", expected_task_id),
        ("source_branch", expected_source_branch),
        ("target_branch", expected_target_branch),
        ("base_commit_sha", expected_base_commit_sha),
    )
    for field, expected in exact_values:
        if proposal.get(field) != expected:
            errors.append(f"{field}: does not match the trusted review plan")

    if not isinstance(expected_base_commit_sha, str) or not _SHA_RE.fullmatch(expected_base_commit_sha):
        errors.append("trusted plan: invalid base commit SHA")

    if not _valid_timestamp(proposal.get("generated_at")):
        errors.append("generated_at: invalid ISO-8601 timestamp or missing timezone")

    summary = proposal.get("summary")
    if not isinstance(summary, str) or not summary.strip() or len(summary) > 4000:
        errors.append("summary: must contain 1 to 4000 characters")

    if proposal.get("status") != "proposed":
        errors.append("status: proposal must remain proposed")

    try:
        allowed = set(allowed_paths)
    except TypeError:
        allowed = set()
        errors.append("trusted allowed_paths: invalid list")
    if not allowed or any(not _safe_path(path) for path in allowed):
        errors.append("trusted allowed_paths: empty or unsafe path set")

    changes = proposal.get("changes")
    if not isinstance(changes, list) or not changes or len(changes) > _MAX_CHANGES:
        errors.append("changes: must contain 1 to 25 change records")
        changes = []

    seen: set[str] = set()
    for index, change in enumerate(changes):
        prefix = f"changes[{index}]"
        if not isinstance(change, dict):
            errors.append(f"{prefix}: must be an object")
            continue
        missing_change = sorted(_ALLOWED_CHANGE - set(change))
        extra_change = sorted(set(change) - _ALLOWED_CHANGE)
        if missing_change:
            errors.append(f"{prefix}: missing fields: " + ", ".join(missing_change))
        if extra_change:
            errors.append(f"{prefix}: unexpected fields: " + ", ".join(extra_change))

        path = change.get("path")
        if not _safe_path(path):
            errors.append(f"{prefix}.path: unsafe or invalid relative path")
        elif path in seen:
            errors.append(f"{prefix}.path: duplicate path")
        else:
            seen.add(path)
            if path not in allowed:
                errors.append(f"{prefix}.path: outside the trusted review allowlist")

        if change.get("action") not in {"create", "update"}:
            errors.append(f"{prefix}.action: only create or update proposals are allowed")
        rationale = change.get("rationale")
        if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 2000:
            errors.append(f"{prefix}.rationale: must contain 1 to 2000 characters")
        diff = change.get("diff")
        if not isinstance(diff, str) or not diff.strip() or len(diff) > _MAX_DIFF_CHARS:
            errors.append(f"{prefix}.diff: must contain 1 to 50000 characters")
        elif "\x00" in diff:
            errors.append(f"{prefix}.diff: binary/NUL content is not accepted")

    tests = proposal.get("tests_to_run")
    if not isinstance(tests, list) or len(tests) > 30 or any(
        not isinstance(item, str) or not item.strip() or len(item) > 500 for item in tests
    ):
        errors.append("tests_to_run: invalid test list")

    risks = proposal.get("risks")
    if not isinstance(risks, list) or len(risks) > 30 or any(
        not isinstance(item, str) or not item.strip() or len(item) > 2000 for item in risks
    ):
        errors.append("risks: invalid risk list")

    return errors


def proposal_is_valid(proposal: Any, **kwargs: Any) -> bool:
    """Boolean wrapper; any ambiguity or validation error blocks."""
    return not validate_proposal(proposal, **kwargs)
