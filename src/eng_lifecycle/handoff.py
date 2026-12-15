from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .approval import read_json
from .config import LifecycleError
from .gitops import git_dir, run_git
from .workspace import workspace_audit


_DISPOSITIONS = frozenset({"include", "preserve", "defer"})


def registered_workspace_paths(root: Path) -> list[Path]:
    directory = git_dir(root) / "engineering-lifecycle" / "workspace-audits"
    if not directory.exists():
        raise LifecycleError(
            "No workspace audit scope is registered; run workspace-audit with "
            "all active workspace roots before checkpointing"
        )
    if not directory.is_dir():
        raise LifecycleError(f"Workspace audit storage is not a directory: {directory}")

    audits = sorted(
        directory.glob("*.json"),
        key=lambda path: (path.stat().st_mtime_ns, path.name),
    )
    if not audits:
        raise LifecycleError(
            "No workspace audit snapshot is registered; run workspace-audit with "
            "all active workspace roots before checkpointing"
        )

    latest = read_json(audits[-1])
    repositories = latest.get("repositories")
    if type(latest.get("schema")) is not int or latest["schema"] != 1:
        raise LifecycleError("Unsupported workspace audit snapshot schema")
    if not isinstance(repositories, list):
        raise LifecycleError("Workspace audit snapshot repositories are malformed")

    paths = {root.resolve()}
    for repository in repositories:
        if not isinstance(repository, dict):
            raise LifecycleError("Workspace audit repository record is malformed")
        input_paths = repository.get("input_paths")
        if not isinstance(input_paths, list) or not all(
            isinstance(value, str) and value for value in input_paths
        ):
            raise LifecycleError("Workspace audit input paths are malformed")
        for value in input_paths:
            path = Path(value).resolve()
            if not path.is_dir():
                raise LifecycleError(f"Registered workspace is unavailable: {path}")
            paths.add(path)
    return sorted(paths)


def audit_workspaces(root: Path) -> dict[str, Any]:
    return workspace_audit(root, registered_workspace_paths(root))


def candidate_paths(root: Path, base: str) -> set[tuple[str, str]]:
    output = run_git(
        root,
        ["diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD"],
    ).stdout
    return {(str(root.resolve()), path) for path in output.split("\0") if path}


def required_handoff_paths(
    root: Path, base: str, audit: dict[str, Any]
) -> tuple[list[dict[str, str]], set[tuple[str, str]]]:
    if audit.get("complete") is not True:
        incomplete = []
        for repository in audit.get("repositories", []):
            if not isinstance(repository, dict):
                continue
            for worktree in repository.get("worktrees", []):
                if isinstance(worktree, dict) and worktree.get("inventory_error"):
                    incomplete.append(
                        f"{worktree.get('path', '<unknown>')}: "
                        f"{worktree['inventory_error']}"
                    )
        details = "; ".join(incomplete) or "one or more workspaces could not be inventoried"
        raise LifecycleError(f"Workspace audit is incomplete: {details}")

    paths: set[tuple[str, str]] = set()
    repositories = audit.get("repositories")
    if not isinstance(repositories, list):
        raise LifecycleError("Workspace audit repositories are malformed")
    for repository in repositories:
        if not isinstance(repository, dict):
            raise LifecycleError("Workspace audit repository record is malformed")
        worktrees = repository.get("worktrees")
        if not isinstance(worktrees, list):
            raise LifecycleError("Workspace audit worktrees are malformed")
        for worktree in worktrees:
            if not isinstance(worktree, dict):
                raise LifecycleError("Workspace audit worktree record is malformed")
            worktree_path = worktree.get("path")
            changes = worktree.get("changes")
            if not isinstance(worktree_path, str) or not isinstance(changes, list):
                raise LifecycleError("Workspace audit worktree changes are malformed")
            resolved_worktree = str(Path(worktree_path).resolve())
            for change in changes:
                if not isinstance(change, dict):
                    raise LifecycleError("Workspace audit change record is malformed")
                changed = [change.get("path"), change.get("original_path")]
                for value in changed:
                    if value is None:
                        continue
                    if not isinstance(value, str) or not value:
                        raise LifecycleError("Workspace audit changed path is malformed")
                    paths.add((resolved_worktree, value))

    feature_paths = candidate_paths(root, base)
    paths.update(feature_paths)
    records = [
        {"worktree": worktree, "path": path}
        for worktree, path in sorted(paths)
    ]
    return records, feature_paths


def _validate_disposition(value: object, *, source: str) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != {
        "worktree",
        "path",
        "task",
        "disposition",
        "reason",
    }:
        raise LifecycleError(
            f"{source} must contain worktree, path, task, disposition, and reason"
        )
    worktree = value["worktree"]
    path = value["path"]
    task = value["task"]
    disposition = value["disposition"]
    reason = value["reason"]
    if not isinstance(worktree, str) or not Path(worktree).is_absolute():
        raise LifecycleError(f"{source} worktree must be an absolute path")
    if (
        not isinstance(path, str)
        or not path
        or Path(path).is_absolute()
        or ".." in Path(path).parts
        or Path(path).as_posix() != path
    ):
        raise LifecycleError(f"{source} path must be a normalized relative path")
    if not isinstance(task, str) or not task.strip():
        raise LifecycleError(f"{source} task owner may not be empty")
    if not isinstance(disposition, str) or disposition not in _DISPOSITIONS:
        raise LifecycleError(
            f"{source} disposition must be include, preserve, or defer"
        )
    if not isinstance(reason, str) or not reason.strip():
        raise LifecycleError(f"{source} reason may not be empty")
    return {
        "worktree": str(Path(worktree).resolve()),
        "path": path,
        "task": task.strip(),
        "disposition": disposition,
        "reason": reason.strip(),
    }


def parse_path_dispositions(values: list[str]) -> list[dict[str, str]]:
    parsed = []
    seen = set()
    for value in values:
        try:
            record = json.loads(value)
        except json.JSONDecodeError as error:
            raise LifecycleError(
                "--path-disposition must be a JSON object"
            ) from error
        disposition = _validate_disposition(record, source="Path disposition")
        key = (disposition["worktree"], disposition["path"])
        if key in seen:
            raise LifecycleError(
                f"Duplicate path disposition: {disposition['worktree']}:{disposition['path']}"
            )
        seen.add(key)
        parsed.append(disposition)
    return parsed


def validate_stored_dispositions(value: object) -> list[dict[str, str]]:
    if not isinstance(value, list):
        raise LifecycleError("Checkpoint path dispositions are malformed")
    dispositions = [
        _validate_disposition(item, source="Checkpoint path disposition")
        for item in value
    ]
    keys = [(item["worktree"], item["path"]) for item in dispositions]
    if len(set(keys)) != len(keys):
        raise LifecycleError("Checkpoint contains duplicate path dispositions")
    return dispositions


def merge_path_dispositions(
    required: list[dict[str, str]],
    previous: object,
    supplied: list[dict[str, str]],
    feature_paths: set[tuple[str, str]],
) -> list[dict[str, str]]:
    required_keys = {
        (item["worktree"], item["path"])
        for item in required
    }
    records: dict[tuple[str, str], dict[str, str]] = {}
    old_records = (
        validate_stored_dispositions(previous)
        if previous is not None
        else []
    )
    for item in old_records:
        key = (item["worktree"], item["path"])
        if key not in required_keys:
            continue
        records[key] = item

    for item in supplied:
        key = (item["worktree"], item["path"])
        records[key] = item

    missing = sorted(required_keys - set(records))
    if missing:
        rendered = ", ".join(f"{worktree}:{path}" for worktree, path in missing)
        raise LifecycleError(
            "Checkpoint requires an explicit task owner and disposition for each "
            f"changed path; missing: {rendered}"
        )

    for key in feature_paths:
        record = records[key]
        if record["disposition"] != "include":
            raise LifecycleError(
                f"Feature-branch path must have disposition include: {key[0]}:{key[1]}"
            )
    return [records[key] for key in sorted(records)]


def validate_handoff(
    required: list[dict[str, str]],
    feature_paths: set[tuple[str, str]],
    checkpoint: dict[str, Any] | None,
) -> dict[str, Any]:
    if checkpoint is None:
        raise LifecycleError(
            "Lifecycle transition requires a checkpoint with workspace path ownership"
        )
    if "path_dispositions" not in checkpoint:
        raise LifecycleError(
            "Latest checkpoint predates path ownership; create a structured checkpoint"
        )
    dispositions = validate_stored_dispositions(checkpoint["path_dispositions"])
    by_key = {
        (item["worktree"], item["path"]): item
        for item in dispositions
    }
    required_keys = {
        (item["worktree"], item["path"])
        for item in required
    }
    missing = sorted(required_keys - set(by_key))
    if missing:
        rendered = ", ".join(f"{worktree}:{path}" for worktree, path in missing)
        raise LifecycleError(
            "Workspace changed after the latest checkpoint; record ownership for: "
            + rendered
        )
    for key in feature_paths:
        if by_key[key]["disposition"] != "include":
            raise LifecycleError(
                f"Feature-branch path must have disposition include: {key[0]}:{key[1]}"
            )
    audit_id = checkpoint.get("workspace_audit_id")
    audit_hash = checkpoint.get("workspace_audit_sha256")
    if (
        not isinstance(audit_id, str)
        or len(audit_id) != 32
        or not isinstance(audit_hash, str)
        or len(audit_hash) != 64
    ):
        raise LifecycleError(
            "Latest checkpoint does not contain a valid workspace audit reference"
        )
    return {
        "checkpoint_id": checkpoint["checkpoint_id"],
        "workspace_audit_id": audit_id,
        "path_disposition_count": len(dispositions),
    }


def validate_staged_paths(
    root: Path, dispositions: list[dict[str, str]]
) -> None:
    output = run_git(
        root,
        ["diff", "--cached", "--name-only", "--no-renames", "-z"],
    ).stdout
    allowed = {
        (item["worktree"], item["path"]): item
        for item in dispositions
    }
    worktree = str(root.resolve())
    for path in (value for value in output.split("\0") if value):
        record = allowed.get((worktree, path))
        if record is None or record["disposition"] != "include":
            raise LifecycleError(
                f"Refusing to commit a path not assigned to this task: {path}"
            )


def validate_commit_scope(
    root: Path, paths: list[str], dispositions: list[dict[str, str]]
) -> None:
    tracked = run_git(
        root,
        ["diff", "--name-only", "--no-renames", "-z", "HEAD", "--", *paths],
    ).stdout
    untracked = run_git(
        root,
        [
            "ls-files",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            *paths,
        ],
    ).stdout
    allowed = {
        (item["worktree"], item["path"]): item
        for item in dispositions
    }
    worktree = str(root.resolve())
    for path in {
        value
        for output in (tracked, untracked)
        for value in output.split("\0")
        if value
    }:
        record = allowed.get((worktree, path))
        if record is None or record["disposition"] != "include":
            raise LifecycleError(
                f"Refusing to commit a path not assigned include to this task: {path}"
            )
