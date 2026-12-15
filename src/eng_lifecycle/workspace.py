from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import LifecycleError
from .evidence import write_json
from .gitops import GitError, git_dir, repository_root, run_git


def _parse_worktrees(output: str) -> list[dict[str, Any]]:
    worktrees: list[dict[str, Any]] = []
    current: dict[str, Any] = {}

    def finish() -> None:
        if current:
            if not current.get("path"):
                raise LifecycleError("Git returned a worktree without a path")
            worktrees.append(current.copy())
            current.clear()

    for field in output.split("\0"):
        if not field:
            finish()
            continue
        key, separator, value = field.partition(" ")
        if key == "worktree":
            finish()
            current["path"] = value if separator else ""
        elif key == "HEAD":
            current["head"] = value
        elif key == "branch":
            current["branch"] = value.removeprefix("refs/heads/")
        elif key in ("detached", "bare"):
            current[key] = True
        elif key in ("locked", "prunable"):
            current[key] = True
            if separator and value:
                current[f"{key}_reason"] = value
    finish()
    if not worktrees:
        raise LifecycleError("Git returned no worktrees")
    return worktrees


def _parse_status(output: str) -> dict[str, Any]:
    headers: dict[str, str] = {}
    changes: list[dict[str, str]] = []
    staged: set[str] = set()
    unstaged: set[str] = set()
    untracked: set[str] = set()
    conflicted: set[str] = set()
    records = output.split("\0")
    index = 0

    while index < len(records):
        record = records[index]
        index += 1
        if not record:
            continue
        if record.startswith("# "):
            key, separator, value = record[2:].partition(" ")
            headers[key] = value if separator else ""
            continue
        if record.startswith("1 "):
            fields = record.split(" ", 8)
            if len(fields) != 9:
                raise LifecycleError("Git returned a malformed ordinary status record")
            kind, status, path = "ordinary", fields[1], fields[8]
        elif record.startswith("2 "):
            fields = record.split(" ", 9)
            if len(fields) != 10 or index >= len(records) or not records[index]:
                raise LifecycleError("Git returned a malformed rename status record")
            kind, status, path = "rename", fields[1], fields[9]
            original_path = records[index]
            index += 1
        elif record.startswith("u "):
            fields = record.split(" ", 9)
            if len(fields) != 10:
                raise LifecycleError("Git returned a malformed conflict status record")
            kind, status, path = "unmerged", fields[1], fields[9]
        elif record.startswith("? "):
            kind, status, path = "untracked", "??", record[2:]
        elif record.startswith("! "):
            continue
        else:
            raise LifecycleError("Git returned an unknown porcelain status record")

        change = {"kind": kind, "status": status, "path": path}
        paths = [path]
        if kind == "rename":
            change["original_path"] = original_path
            paths.append(original_path)
        changes.append(change)
        if kind == "untracked":
            untracked.update(paths)
        else:
            if status[0] != ".":
                staged.update(paths)
            if status[1] != ".":
                unstaged.update(paths)
            if kind == "unmerged":
                conflicted.update(paths)

    ahead_by = None
    behind_by = None
    ahead_behind = headers.get("branch.ab")
    if ahead_behind is not None:
        match = re.fullmatch(r"\+(\d+) -(\d+)", ahead_behind)
        if match is None:
            raise LifecycleError("Git returned malformed upstream divergence")
        ahead_by, behind_by = (int(value) for value in match.groups())

    return {
        "head": headers.get("branch.oid"),
        "branch": headers.get("branch.head"),
        "upstream": headers.get("branch.upstream"),
        "ahead_by": ahead_by,
        "behind_by": behind_by,
        "staged_paths": sorted(staged),
        "unstaged_paths": sorted(unstaged),
        "untracked_paths": sorted(untracked),
        "conflicted_paths": sorted(conflicted),
        "changes": changes,
        "clean": not changes,
    }


def workspace_audit(coordinator: Path, workspace_paths: list[Path]) -> dict[str, Any]:
    if not workspace_paths:
        raise LifecycleError("At least one workspace path is required")

    coordinator_root = repository_root(coordinator)
    started = time.monotonic()
    generated_at = datetime.now(timezone.utc).isoformat()
    repositories: dict[Path, dict[str, Any]] = {}

    for workspace_path in workspace_paths:
        root = repository_root(workspace_path)
        common_git_dir = run_git(
            root,
            ["rev-parse", "--git-common-dir"],
            non_interactive=True,
            read_only=True,
        ).stdout.strip()
        common_path = Path(common_git_dir)
        if not common_path.is_absolute():
            common_path = root / common_path
        common_path = common_path.resolve()

        repository = repositories.get(common_path)
        if repository is None:
            listed = run_git(
                root,
                ["worktree", "list", "--porcelain", "-z"],
                non_interactive=True,
                read_only=True,
            )
            repository = {
                "repository": str(root),
                "common_git_dir": str(common_path),
                "input_paths": [],
                "worktrees": _parse_worktrees(listed.stdout),
            }
            repositories[common_path] = repository
        input_path = str(root)
        if input_path not in repository["input_paths"]:
            repository["input_paths"].append(input_path)

    complete = True
    for repository in repositories.values():
        for worktree in repository["worktrees"]:
            path = Path(worktree["path"])
            worktree["path_exists"] = path.is_dir()
            if not worktree["path_exists"]:
                worktree["inventory_error"] = "worktree path is unavailable"
                complete = False
                continue
            try:
                status = _parse_status(
                    run_git(
                        path,
                        [
                            "status",
                            "--porcelain=v2",
                            "--branch",
                            "--untracked-files=all",
                            "-z",
                        ],
                        non_interactive=True,
                        read_only=True,
                    ).stdout
                )
            except (GitError, LifecycleError) as error:
                worktree["inventory_error"] = str(error)
                complete = False
                continue

            if (
                worktree.get("head")
                and status["head"]
                and worktree["head"] != status["head"]
                and not (
                    status["head"] == "(initial)"
                    and re.fullmatch(r"0+", worktree["head"])
                )
            ):
                worktree["inventory_error"] = (
                    "HEAD changed while the workspace inventory was collected"
                )
                complete = False
            worktree.update(status)

    snapshot = {
        "schema": 1,
        "complete": complete,
        "audit_id": uuid.uuid4().hex,
        "generated_at": generated_at,
        "duration_seconds": round(time.monotonic() - started, 6),
        "coordinator_repository": str(coordinator_root),
        "repositories": list(repositories.values()),
    }
    evidence_path = (
        git_dir(coordinator_root)
        / "engineering-lifecycle"
        / "workspace-audits"
        / f"{snapshot['audit_id']}.json"
    )
    evidence_hash = write_json(evidence_path, snapshot)
    return {
        **snapshot,
        "evidence_path": str(evidence_path),
        "evidence_sha256": evidence_hash,
    }
