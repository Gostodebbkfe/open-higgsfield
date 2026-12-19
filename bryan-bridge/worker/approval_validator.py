#!/usr/bin/env python3
"""Pure approval checks for Bryan Bridge; this module never performs writes."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

_ID_RE = re.compile(r"^[A-Za-z0-9._-]{3,80}$")
_ALLOWED_ACTIONS = {"write_changes", "run_tests"}
_MAX_APPROVAL_TTL = timedelta(minutes=15)
_REQUIRED_FIELDS = {
    "approval_id",
    "task_id",
    "decision",
    "target_branch",
    "approved_action",
    "approved_paths",
    "approved_by",
    "approved_at",
    "expires_at",
}
_ALLOWED_FIELDS = _REQUIRED_FIELDS | {"notes"}


def _parse_datetime(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: missing or invalid timestamp")
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"{field}: invalid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field}: timezone is required")
    return parsed.astimezone(timezone.utc)


def _safe_relative_path(path: Any) -> bool:
    if not isinstance(path, str) or not path or len(path) > 500:
        return False
    if path.startswith("/") or "\\" in path or any(ord(c) < 32 for c in path):
        return False
    if re.match(r"^[A-Za-z]:", path):
        return False
    if any(char in path for char in "*?[]{}"):
        return False
    parts = path.split("/")
    if not all(part not in {"", ".", ".."} for part in parts):
        return False
    if any(part.lower() == ".git" for part in parts):
        return False
    return True


def validate_approval(
    approval: Any,
    *,
    task_id: str,
    target_branch: str,
    action: str,
    requested_paths: Iterable[str],
    now: datetime | None = None,
) -> list[str]:
    """Return validation errors; an empty list means the approval matches exactly.

    The caller must obtain task_id/branch/action/paths from its own trusted,
    reviewed execution plan. This function does not read files, execute tasks,
    access credentials, or contact GitHub.
    """
    errors: list[str] = []
    if not isinstance(approval, dict):
        return ["approval: missing or not a JSON object"]

    missing = sorted(_REQUIRED_FIELDS - set(approval))
    extra = sorted(set(approval) - _ALLOWED_FIELDS)
    if missing:
        errors.append("approval: missing required fields: " + ", ".join(missing))
    if extra:
        errors.append("approval: unexpected fields: " + ", ".join(extra))
    if missing:
        return errors

    for field in ("approval_id", "task_id"):
        value = approval.get(field)
        if not isinstance(value, str) or not _ID_RE.fullmatch(value):
            errors.append(f"{field}: invalid identifier")

    if approval.get("decision") != "approved":
        errors.append("decision: approval is not approved")
    if approval.get("task_id") != task_id:
        errors.append("task_id: does not match the requested task")
    if approval.get("target_branch") != target_branch:
        errors.append("target_branch: does not match the requested branch")
    if action not in _ALLOWED_ACTIONS or approval.get("approved_action") != action:
        errors.append("approved_action: does not exactly match the requested action")

    if not isinstance(approval.get("approved_by"), str) or not approval["approved_by"].strip():
        errors.append("approved_by: missing approver")

    approved_paths = approval.get("approved_paths")
    if (
        not isinstance(approved_paths, list)
        or not approved_paths
        or any(not _safe_relative_path(path) for path in approved_paths)
        or len(set(approved_paths)) != len(approved_paths)
    ):
        errors.append("approved_paths: invalid, empty, unsafe, or duplicated paths")
    else:
        try:
            requested = list(requested_paths)
        except TypeError:
            requested = []
            errors.append("requested_paths: invalid path list")
        if (
            not requested
            or any(not _safe_relative_path(path) for path in requested)
            or len(set(requested)) != len(requested)
        ):
            errors.append("requested_paths: invalid, empty, unsafe, or duplicated paths")
        elif set(approved_paths) != set(requested):
            errors.append("approved_paths: must exactly match the requested path set")

    try:
        approved_at = _parse_datetime(approval.get("approved_at"), "approved_at")
    except ValueError as exc:
        errors.append(str(exc))
        approved_at = None
    try:
        expires_at = _parse_datetime(approval.get("expires_at"), "expires_at")
    except ValueError as exc:
        errors.append(str(exc))
        expires_at = None

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        errors.append("now: timezone is required")
        current = current.replace(tzinfo=timezone.utc)
    else:
        current = current.astimezone(timezone.utc)

    if approved_at is not None and expires_at is not None:
        if expires_at <= approved_at:
            errors.append("expires_at: must be later than approved_at")
        elif expires_at - approved_at > _MAX_APPROVAL_TTL:
            errors.append("expires_at: approval lifetime exceeds 15 minutes")
        if approved_at > current:
            errors.append("approved_at: approval is not active yet")
        if expires_at <= current:
            errors.append("expires_at: approval has expired")

    return errors


def approval_is_valid(approval: Any, **kwargs: Any) -> bool:
    """Boolean convenience wrapper; fail closed on every validation error."""
    return not validate_approval(approval, **kwargs)
