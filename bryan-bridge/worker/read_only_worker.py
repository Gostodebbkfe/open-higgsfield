#!/usr/bin/env python3
"""Read-only poller for Bryan Bridge tasks.

This prototype only reads pending task JSON files and prints them.
It does not execute instructions, write to GitHub, modify the workspace,
install packages, or change branches.
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from typing import Any

OWNER = "Gostodebbkfe"
REPO = "open-higgsfield"
BRANCH = "feature/bryan-bridge"
QUEUE_PATH = "bryan-bridge/queue/pending"
API_ROOT = f"https://api.github.com/repos/{OWNER}/{REPO}"


def github_get(path: str) -> Any:
    request = urllib.request.Request(
        f"{API_ROOT}/{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Bryan-Bridge-ReadOnly-Worker",
        },
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def list_pending() -> list[dict[str, Any]]:
    try:
        entries = github_get(
            f"contents/{QUEUE_PATH}?ref={BRANCH}"
        )
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return []
        raise

    if not isinstance(entries, list):
        raise RuntimeError("Queue path did not return a directory listing.")

    tasks: list[dict[str, Any]] = []
    for entry in entries:
        if entry.get("type") != "file" or not entry.get("name", "").endswith(".json"):
            continue
        item = github_get(
            f"contents/{QUEUE_PATH}/{entry['name']}?ref={BRANCH}"
        )
        import base64
        raw = base64.b64decode(item["content"]).decode("utf-8")
        task = json.loads(raw)
        validate_task(task, entry["name"])
        tasks.append(task)
    return tasks


def validate_task(task: dict[str, Any], filename: str) -> None:
    required = {
        "task_id", "created_at", "instruction",
        "target_branch", "operation", "approval_required"
    }
    missing = sorted(required - set(task))
    if missing:
        raise ValueError(f"{filename}: missing required fields: {missing}")
    if not isinstance(task["task_id"], str) or not task["task_id"]:
        raise ValueError(f"{filename}: invalid task_id")
    if not isinstance(task["instruction"], str) or not task["instruction"].strip():
        raise ValueError(f"{filename}: empty instruction")
    if not isinstance(task["target_branch"], str) or not task["target_branch"].strip():
        raise ValueError(f"{filename}: missing target_branch")
    if task["operation"] not in {
        "read_only", "propose_changes", "write_changes", "run_tests"
    }:
        raise ValueError(f"{filename}: unsupported operation")
    if task["operation"] != "read_only":
        raise ValueError(
            f"{filename}: blocked; prototype accepts read_only tasks only"
        )
    if task["approval_required"] is not True:
        raise ValueError(
            f"{filename}: blocked; approval_required must be true"
        )


def poll_once() -> int:
    tasks = list_pending()
    print(f"Pending read-only tasks found: {len(tasks)}")
    for task in tasks:
        print(json.dumps(task, ensure_ascii=False, indent=2))
    return len(tasks)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--interval",
        type=int,
        default=0,
        help="poll repeatedly every N seconds; default is one poll only",
    )
    args = parser.parse_args()
    if args.interval < 0:
        raise SystemExit("--interval must be >= 0")

    if args.interval == 0:
        poll_once()
        return

    print(f"Read-only polling enabled; interval={args.interval}s. Ctrl+C to stop.")
    try:
        while True:
            try:
                poll_once()
            except Exception as exc:
                print(f"Poll error: {type(exc).__name__}: {exc}")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
