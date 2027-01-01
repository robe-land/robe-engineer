from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from uuid import uuid4
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .approval import read_json
from .config import Check, LifecycleConfig, LifecycleError, load_config
from .evidence import (
    feature_storage_dir,
    monitor_execution,
    run_command,
    sha256_bytes,
    sha256_json,
    unfinished_executions,
    write_json,
)
from .handoff import (
    audit_workspaces,
    merge_path_dispositions,
    parse_path_dispositions,
    required_handoff_paths,
    validate_commit_scope,
    validate_handoff,
    validate_staged_paths,
    validate_stored_dispositions,
)
from .gitops import (
    GitError,
    candidate_tree,
    current_branch,
    dirty_porcelain,
    ensure_clean,
    ensure_no_git_operation,
    git_dir,
    head_commit,
    repository_root,
    run_git,
)
from .metadata import prepare_index
from .workspace import workspace_audit
from .visual import run_visual_verification, validate_visual_evidence


def branch_name(feature: str, prefix: str) -> str:
    if feature.startswith(prefix):
        feature = feature[len(prefix) :]
    slug = feature.strip().strip("/")
    if not slug or slug in (".", ".."):
        raise LifecycleError("Feature name must be a non-empty path-safe name")
    parts = slug.split("/")
    if any(
        not part or part in (".", "..") or any(ch.isspace() for ch in part)
        for part in parts
    ):
        raise LifecycleError("Feature name must be a non-empty path-safe name")
    if not all(ch.isalnum() or ch in ("-", "_", "/") for ch in slug):
        raise LifecycleError(
            "Feature name may contain only letters, digits, hyphens, "
            "underscores, and slashes"
        )
    return prefix + slug


def storage(root: Path, feature: str) -> Path:
    config = load_config(root)
    branch = branch_name(feature, config.feature_prefix)
    return feature_storage_dir(git_dir(root), branch)


def json_text(value: object) -> str:
    return json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False)


_FOCUSED_FINGERPRINT_EXCLUDED_DIRECTORIES = frozenset(
    {
        ".cache",
        ".mypy_cache",
        ".nox",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".venv",
        "__pycache__",
        "build",
        "coverage",
        "dist",
        "env",
        "node_modules",
        "target",
        "vendor",
        "venv",
    }
)


def changed_paths(root: Path) -> list[str]:
    output = run_git(
        root,
        ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
    ).stdout
    records = output.split("\0")
    if records and records[-1] == "":
        records.pop()

    paths = []
    index = 0
    while index < len(records):
        record = records[index]
        if len(record) < 4 or record[2] != " " or not record[3:]:
            raise LifecycleError("Git returned malformed NUL-delimited status")
        status = record[:2]
        paths.append(record[3:])
        index += 1
        if "R" in status or "C" in status:
            if index >= len(records) or not records[index]:
                raise LifecycleError("Git returned an incomplete rename or copy status")
            paths.append(records[index])
            index += 1
    return paths


def working_tree_state(root: Path) -> dict[str, object]:
    changes = dirty_porcelain(root).splitlines()
    return {
        "head": head_commit(root),
        "worktree_clean": not changes,
        "changes": changes,
        "changed_paths": changed_paths(root),
    }


def focused_git_state(root: Path) -> dict[str, object]:
    return {
        "branch": current_branch(root),
        **working_tree_state(root),
    }


def focused_content_fingerprint(
    root: Path,
    explicitly_included_paths: list[str],
    *,
    include_worktree: bool = True,
) -> dict[str, object]:
    explicit_paths = set(explicitly_included_paths)
    paths = explicit_paths.copy()
    if include_worktree:
        try:
            tracked = run_git(root, ["ls-files", "--cached", "-z"]).stdout.split("\0")
            untracked = run_git(
                root, ["ls-files", "--others", "--exclude-standard", "-z"]
            ).stdout.split("\0")
        except (GitError, UnicodeError) as error:
            raise LifecycleError(
                f"Unable to enumerate focused verification inputs: {error}"
            ) from error
        paths.update(
            path
            for path in (*tracked, *untracked)
            if path
            and not (set(Path(path).parts) & _FOCUSED_FINGERPRINT_EXCLUDED_DIRECTORIES)
        )
    manifest = []
    for relative_path in sorted(paths):
        path = root.joinpath(*relative_path.split("/"))
        try:
            if path.is_symlink():
                link_target = str(path.readlink())
                resolved = path.resolve(strict=True)
                kind = "symlink"
            else:
                link_target = None
                resolved = path.resolve(strict=True)
                kind = "file"
            if not resolved.is_relative_to(root) or not resolved.is_file():
                raise LifecycleError(
                    f"Focused verification input is not an in-repository file: "
                    f"{relative_path}"
                )
            entry = {
                "path": relative_path,
                "kind": kind,
                "sha256": sha256_bytes(resolved.read_bytes()),
            }
            if link_target is not None:
                entry["link_target"] = link_target
            manifest.append(entry)
        except (OSError, RuntimeError, UnicodeError) as error:
            raise LifecycleError(
                f"Unable to fingerprint focused verification input "
                f"{relative_path}: {error}"
            ) from error

    try:
        digest = sha256_json(manifest)
    except UnicodeError as error:
        raise LifecycleError(
            f"Unable to fingerprint focused verification inputs: {error}"
        ) from error
    return {
        "algorithm": "sha256",
        "digest": digest,
        "file_count": len(manifest),
    }


def runtime_content_fingerprint(paths: list[str | Path]) -> dict[str, object]:
    manifest = []
    roots: dict[Path, tuple[Path, str | None]] = {}
    for raw_path in paths:
        path = Path(raw_path)
        link_target = str(path.readlink()) if path.is_symlink() else None
        resolved = path.resolve(strict=True)
        if not resolved.is_file() and not resolved.is_dir():
            raise LifecycleError(
                f"Runtime fingerprint input is not a file or directory: {path}"
            )
        roots[resolved] = (path, link_target)

    for root_path, (source_path, link_target) in sorted(
        roots.items(), key=lambda item: str(item[0])
    ):
        if root_path.is_file():
            manifest.append(
                {
                    "path": str(source_path),
                    "resolved_path": str(root_path),
                    "kind": "symlink" if link_target is not None else "file",
                    "link_target": link_target,
                    "sha256": sha256_bytes(root_path.read_bytes()),
                }
            )
            continue

        manifest.append(
            {
                "path": str(source_path),
                "resolved_path": str(root_path),
                "kind": "directory",
                "link_target": link_target,
            }
        )

        def raise_walk_error(error: OSError) -> None:
            raise error

        for current, directories, files in os.walk(
            root_path, followlinks=False, onerror=raise_walk_error
        ):
            current_path = Path(current)
            directories.sort()
            for directory in directories:
                child = current_path / directory
                if child.is_symlink():
                    try:
                        resolved_child = child.resolve(strict=True)
                    except FileNotFoundError:
                        manifest.append(
                            {
                                "path": child.relative_to(root_path).as_posix(),
                                "root": str(root_path),
                                "kind": "symlink",
                                "link_target": str(child.readlink()),
                                "target_exists": False,
                            }
                        )
                    else:
                        if resolved_child.is_dir():
                            raise LifecycleError(
                                f"Runtime fingerprint contains a symlink directory: {child}"
                            )
            for name in sorted(files):
                path = current_path / name
                if path.suffix == ".pyc":
                    source_name = path.name.split(".", 1)[0] + ".py"
                    source_path = (
                        path.parent.parent / source_name
                        if path.parent.name == "__pycache__"
                        else path.with_suffix(".py")
                    )
                    if source_path.is_file():
                        continue
                file_link_target = str(path.readlink()) if path.is_symlink() else None
                try:
                    resolved = path.resolve(strict=True)
                except FileNotFoundError:
                    if file_link_target is None:
                        raise
                    manifest.append(
                        {
                            "path": path.relative_to(root_path).as_posix(),
                            "root": str(root_path),
                            "kind": "symlink",
                            "link_target": file_link_target,
                            "target_exists": False,
                        }
                    )
                    continue
                if not resolved.is_file():
                    raise LifecycleError(
                        f"Runtime fingerprint input is not a file: {path}"
                    )
                entry = {
                    "path": path.relative_to(root_path).as_posix(),
                    "root": str(root_path),
                    "kind": "symlink" if file_link_target is not None else "file",
                    "sha256": sha256_bytes(resolved.read_bytes()),
                }
                if file_link_target is not None:
                    entry["link_target"] = file_link_target
                    entry["target_exists"] = True
                manifest.append(entry)

    return {
        "algorithm": "sha256",
        "digest": sha256_json(manifest),
        "file_count": sum(entry.get("kind") != "directory" for entry in manifest),
    }


def git_toolchain_context(root: Path) -> dict[str, object] | None:
    executable = shutil.which("git")
    if executable is None or not Path(executable).is_absolute():
        return None
    try:
        executable_fingerprint = runtime_content_fingerprint([executable])
        version = subprocess.run(
            [executable, "--version"],
            cwd=root,
            check=False,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
        exec_path = subprocess.run(
            [executable, "--exec-path"],
            cwd=root,
            check=False,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
        config = subprocess.run(
            [executable, "config", "--show-origin", "--null", "--list"],
            cwd=root,
            check=False,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
        if any(
            result.returncode != 0 or result.stderr
            for result in (version, exec_path, config)
        ):
            return None
        helper_directory = exec_path.stdout.decode("utf-8").strip()
        if not helper_directory or not Path(helper_directory).is_absolute():
            return None
        helpers_fingerprint = runtime_content_fingerprint([helper_directory])
        return {
            "executable": executable_fingerprint["digest"],
            "version": sha256_bytes(version.stdout),
            "helpers": helpers_fingerprint["digest"],
            "configuration": sha256_bytes(config.stdout),
        }
    except (
        LifecycleError,
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        UnicodeError,
    ):
        return None


def readiness_reuse_context(root: Path, config: LifecycleConfig) -> dict[str, object]:
    context = config.readiness_reuse_context
    if context is None:
        return {"reusable": False, "reason": "not-configured"}
    if context["deterministic"] is not True:
        return {"reusable": False, "reason": "not-declared-deterministic"}
    if any(check.authorization for check in config.gate_commands("readiness_gate")):
        return {"reusable": False, "reason": "special-authorization"}
    if any(
        os.environ.get(name)
        for name in (
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "GIT_COMMON_DIR",
        )
    ):
        return {"reusable": False, "reason": "git-context-override"}

    try:
        inputs = focused_content_fingerprint(
            root, context["inputs"], include_worktree=False
        )
        environment = {
            name: (
                None
                if name not in os.environ
                else sha256_bytes(os.environ[name].encode("utf-8"))
            )
            for name in context["environment"]
        }
        executable = shutil.which(context["python"])
        if executable is None or not Path(executable).is_absolute():
            return {"reusable": False, "reason": "python-unavailable"}
        git_context = git_toolchain_context(root)
        if git_context is None:
            return {"reusable": False, "reason": "git-probe-failed"}
        probe = """
import hashlib
import importlib.metadata
import json
import pathlib
import sys
import sysconfig

def distribution_state(name):
    distribution = importlib.metadata.distribution(name)
    files = distribution.files
    if files is None:
        raise RuntimeError("distribution files are unavailable")
    manifest = []
    for item in sorted(files, key=str):
        path = distribution.locate_file(item)
        if not path.is_file():
            raise RuntimeError("distribution file is unavailable")
        manifest.append([str(item), hashlib.sha256(path.read_bytes()).hexdigest()])
    encoded = json.dumps(manifest, separators=(",", ":"), ensure_ascii=False)
    return {
        "version": distribution.version,
        "files_sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
    }

paths = sysconfig.get_paths()
stdlib_paths = []
for key in ("stdlib", "platstdlib"):
    value = paths.get(key)
    if not value or pathlib.Path(value).name in ("site-packages", "dist-packages"):
        continue
    configured_path = pathlib.Path(value)
    if not configured_path.exists():
        if key == "stdlib" or any(
            entry
            and pathlib.Path(entry).resolve(strict=False)
            == configured_path.resolve(strict=False)
            for entry in sys.path
        ):
            raise RuntimeError("configured standard library path is unavailable")
        continue
    path = str(configured_path.resolve(strict=True))
    if path not in stdlib_paths:
        stdlib_paths.append(path)
if not stdlib_paths:
    raise RuntimeError("standard library paths are unavailable")

library_name = (
    sysconfig.get_config_var("LDLIBRARY")
    or sysconfig.get_config_var("DLLLIBRARY")
)
library_dir = sysconfig.get_config_var("LIBDIR")
library_path = (
    pathlib.Path(library_dir, library_name)
    if library_name and library_dir
    else None
)
python_libraries = []
if sys.platform == "linux":
    mappings = pathlib.Path("/proc/self/maps")
    if not mappings.is_file():
        raise RuntimeError("Python runtime mappings are unavailable")
    for line in mappings.read_text(encoding="utf-8").splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) != 6 or "libpython" not in fields[5]:
            continue
        mapped_path = fields[5]
        if mapped_path.endswith(" (deleted)"):
            raise RuntimeError("Python runtime library is unavailable")
        path = pathlib.Path(mapped_path)
        if not path.is_file():
            raise RuntimeError("Python runtime library is unavailable")
        python_libraries.append(str(path.resolve(strict=True)))
elif library_path is not None:
    if not library_path.is_file():
        raise RuntimeError("Python runtime library is unavailable")
    python_libraries.append(str(library_path.resolve(strict=True)))

print(json.dumps({
    "executable": sys.executable,
    "version": sys.version,
    "platform": sys.platform,
    "prefix": sys.prefix,
    "base_prefix": sys.base_prefix,
    "sys_path": sys.path,
    "stdlib_paths": stdlib_paths,
    "python_libraries": sorted(set(python_libraries)),
    "distributions": {
        name: distribution_state(name) for name in sys.argv[1:]
    },
}, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
"""
        completed = subprocess.run(
            [executable, "-c", probe, *context["distributions"]],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
        if completed.returncode != 0:
            return {"reusable": False, "reason": "python-probe-failed"}
        runtime = json.loads(completed.stdout)
        if (
            not isinstance(runtime, dict)
            or not isinstance(runtime.get("executable"), str)
            or not isinstance(runtime.get("stdlib_paths"), list)
            or not all(isinstance(path, str) for path in runtime["stdlib_paths"])
            or not runtime["stdlib_paths"]
            or not isinstance(runtime.get("python_libraries"), list)
            or not all(isinstance(path, str) for path in runtime["python_libraries"])
        ):
            return {"reusable": False, "reason": "python-probe-invalid"}
        python_paths: list[str | Path] = [
            executable,
            runtime["executable"],
            *runtime["stdlib_paths"],
        ]
        python_paths.extend(runtime["python_libraries"])
        runtime["files"] = runtime_content_fingerprint(python_paths)
        return {
            "reusable": True,
            "sha256": sha256_json(
                {
                    "inputs": inputs,
                    "environment": environment,
                    "runtime": runtime,
                    "git": git_context,
                }
            ),
        }
    except LifecycleError:
        return {"reusable": False, "reason": "input-unavailable"}
    except (
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
        UnicodeError,
        json.JSONDecodeError,
    ):
        return {"reusable": False, "reason": "context-probe-failed"}


def validate_checkpoint_record(
    record: dict[str, object], path: Path, root: Path, branch: str
) -> None:
    required = (
        "schema",
        "repository",
        "branch",
        "checkpoint_id",
        "timestamp",
        "recorded_git_state",
        "completed_work",
        "remaining_work",
        "known_blockers",
        "recommended_next_action",
    )
    missing = [key for key in required if key not in record]
    if missing:
        raise LifecycleError(
            "Invalid checkpoint record; missing fields: " + ", ".join(missing)
        )
    if type(record["schema"]) is not int or record["schema"] != 1:
        raise LifecycleError("Unsupported checkpoint record schema")
    if record["repository"] != str(root) or record["branch"] != branch:
        raise LifecycleError("Checkpoint record does not match the current feature")
    checkpoint_id = record["checkpoint_id"]
    if (
        not isinstance(checkpoint_id, str)
        or not re.fullmatch(r"[0-9a-f]{32}", checkpoint_id)
        or path.stem != checkpoint_id
    ):
        raise LifecycleError("Checkpoint identifier is malformed")
    timestamp = record["timestamp"]
    if not isinstance(timestamp, str):
        raise LifecycleError("Checkpoint timestamp is malformed")
    try:
        parsed_timestamp = datetime.fromisoformat(timestamp)
        if parsed_timestamp.tzinfo is None:
            raise ValueError("timezone missing")
    except ValueError as error:
        raise LifecycleError("Checkpoint timestamp is malformed") from error

    state = record["recorded_git_state"]
    if not isinstance(state, dict):
        raise LifecycleError("Checkpoint Git state is malformed")
    if (
        not isinstance(state.get("head"), str)
        or not state["head"]
        or type(state.get("worktree_clean")) is not bool
        or not isinstance(state.get("changes"), list)
        or not all(isinstance(item, str) for item in state["changes"])
        or not isinstance(state.get("changed_paths"), list)
        or not all(isinstance(item, str) for item in state["changed_paths"])
    ):
        raise LifecycleError("Checkpoint Git state is malformed")
    for field in ("completed_work", "remaining_work", "known_blockers"):
        value = record[field]
        if not isinstance(value, list) or not all(
            isinstance(item, str) and item.strip() for item in value
        ):
            raise LifecycleError(f"Checkpoint {field} is malformed")
    if (
        not isinstance(record["recommended_next_action"], str)
        or not record["recommended_next_action"].strip()
    ):
        raise LifecycleError("Checkpoint recommended next action is malformed")
    if "path_dispositions" in record:
        validate_stored_dispositions(record["path_dispositions"])
        audit_id = record.get("workspace_audit_id")
        audit_hash = record.get("workspace_audit_sha256")
        handoff_hash = record.get("path_dispositions_sha256")
        if (
            not isinstance(audit_id, str)
            or not re.fullmatch(r"[0-9a-f]{32}", audit_id)
            or not isinstance(audit_hash, str)
            or not re.fullmatch(r"[0-9a-f]{64}", audit_hash)
            or not isinstance(handoff_hash, str)
            or not re.fullmatch(r"[0-9a-f]{64}", handoff_hash)
            or handoff_hash != sha256_json(record["path_dispositions"])
        ):
            raise LifecycleError("Checkpoint workspace handoff reference is malformed")


def latest_checkpoint(root: Path, branch: str) -> dict[str, object] | None:
    directory = storage(root, branch) / "checkpoints"
    if not directory.exists():
        return None
    if not directory.is_dir():
        raise LifecycleError(f"Checkpoint storage is not a directory: {directory}")

    records = []
    for path in directory.glob("*.json"):
        record = read_json(path)
        validate_checkpoint_record(record, path, root, branch)
        records.append(record)
    if not records:
        return None
    return max(
        records,
        key=lambda record: (
            datetime.fromisoformat(str(record["timestamp"])).astimezone(timezone.utc),
            str(record["checkpoint_id"]),
        ),
    )


def validate_current_handoff(
    root: Path, config: LifecycleConfig, branch: str
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    audit = audit_workspaces(root)
    required, feature_paths = required_handoff_paths(root, config.base, audit)
    checkpoint = latest_checkpoint(root, branch)
    handoff = validate_handoff(required, feature_paths, checkpoint)
    if checkpoint is None:
        raise LifecycleError("Lifecycle handoff checkpoint is missing")
    return audit, checkpoint, handoff


def cmd_start(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    ensure_no_git_operation(root)
    ensure_clean(root)
    branch = current_branch(root)
    generated_pattern = re.escape(config.feature_prefix) + r"next-[0-9a-f]{32}"
    if re.fullmatch(generated_pattern, branch):
        remote = run_git(
            root, ["ls-remote", "--heads", "origin", f"refs/heads/{branch}"]
        )
        if remote.stdout.strip():
            raise LifecycleError("Generated working branch is not local-only")
        print(
            json_text({"repository": str(root), "branch": branch, "base": config.base})
        )
        return 0
    if branch != config.base:
        raise LifecycleError(
            f"Start requires checkout of {config.base} or a generated disposable feature branch"
        )
    run_git(root, ["fetch", "origin", config.base])
    remote = "FETCH_HEAD"
    result = run_git(root, ["merge-base", "--is-ancestor", "HEAD", remote], check=False)
    if result.returncode != 0:
        raise LifecycleError("Local base is ahead of or divergent from origin")
    run_git(root, ["merge", "--ff-only", remote])
    for _ in range(10):
        branch = f"{config.feature_prefix}next-{uuid.uuid4().hex}"
        run_git(root, ["check-ref-format", "--branch", branch])
        existing = run_git(
            root,
            ["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
            check=False,
        )
        if existing.returncode == 0:
            continue
        if existing.returncode != 1:
            raise LifecycleError("Unable to inspect generated working branch")
        remote = run_git(
            root, ["ls-remote", "--heads", "origin", f"refs/heads/{branch}"]
        )
        if remote.stdout.strip():
            continue
        run_git(root, ["switch", "-c", branch])
        print(
            json_text({"repository": str(root), "branch": branch, "base": config.base})
        )
        return 0
    raise LifecycleError("Unable to allocate a unique working branch")


def cmd_continue(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    ensure_no_git_operation(root)
    branch = current_branch(root)
    feature = branch_name(args.feature, config.feature_prefix)
    if branch != feature:
        raise LifecycleError("Feature identifier does not match the current branch")
    if not branch.startswith(config.feature_prefix):
        raise LifecycleError(
            f"Continue requires a {config.feature_prefix} feature branch"
        )
    current_state = working_tree_state(root)
    checkpoint = latest_checkpoint(root, branch)
    ownership_verified = False
    workspace_summary: dict[str, object] = {
        "complete": False,
        "error": "No workspace handoff has been verified",
    }
    if checkpoint is not None:
        try:
            audit = audit_workspaces(root)
            required, feature_paths = required_handoff_paths(root, config.base, audit)
            handoff = validate_handoff(required, feature_paths, checkpoint)
            ownership_verified = True
            workspace_summary = {
                "audit_id": audit["audit_id"],
                "complete": audit["complete"],
                "duration_seconds": audit["duration_seconds"],
                "path_disposition_count": handoff["path_disposition_count"],
            }
        except LifecycleError as error:
            workspace_summary = {"complete": False, "error": str(error)}
    if checkpoint is not None:
        checkpoint = {
            **checkpoint,
            "current_git_state": current_state,
            "git_state_matches": (checkpoint["recorded_git_state"] == current_state),
        }
    print(
        json_text(
            {
                "repository": str(root),
                "branch": branch,
                "base": config.base,
                "worktree_clean": current_state["worktree_clean"],
                "changes": current_state["changes"],
                "ownership_verified": ownership_verified,
                "workspace_audit": workspace_summary,
                "latest_checkpoint": checkpoint,
                "unfinished_executions": unfinished_executions(
                    git_dir(root), root, branch, getattr(args, "execution_id", None)
                ),
            }
        )
    )
    return 0


def cmd_execution_status(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    if not args.feature.strip():
        raise LifecycleError("Feature identifier may not be empty")
    print(
        json_text(
            {
                "repository": str(root),
                "branch": args.feature,
                "unfinished_executions": unfinished_executions(
                    git_dir(root), root, args.feature, None
                ),
            }
        )
    )
    return 0


def cmd_checkpoint(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    ensure_no_git_operation(root)
    branch = current_branch(root)
    feature = branch_name(args.feature, config.feature_prefix)
    if branch != feature:
        raise LifecycleError("Feature identifier does not match the current branch")
    if not branch.startswith(config.feature_prefix):
        raise LifecycleError(
            f"Checkpoint requires a {config.feature_prefix} feature branch"
        )
    next_action = args.next_action.strip()
    if not next_action:
        raise LifecycleError("Recommended next action may not be empty")
    work_items = {}
    for field in ("completed", "remaining", "blocker"):
        values = [value.strip() for value in getattr(args, field)]
        if any(not value for value in values):
            raise LifecycleError(f"Checkpoint {field} entries may not be empty")
        work_items[field] = values

    audit = audit_workspaces(root)
    required, feature_paths = required_handoff_paths(root, config.base, audit)
    previous = latest_checkpoint(root, branch)
    supplied = parse_path_dispositions(args.path_disposition)
    dispositions = merge_path_dispositions(
        required,
        previous.get("path_dispositions") if previous is not None else None,
        supplied,
        feature_paths,
    )

    checkpoint_id = uuid.uuid4().hex
    record = {
        "schema": 1,
        "repository": str(root),
        "branch": branch,
        "checkpoint_id": checkpoint_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "recorded_git_state": working_tree_state(root),
        "completed_work": work_items["completed"],
        "remaining_work": work_items["remaining"],
        "known_blockers": work_items["blocker"],
        "recommended_next_action": next_action,
        "workspace_audit_id": audit["audit_id"],
        "workspace_audit_sha256": audit["evidence_sha256"],
        "workspace_audit_duration_seconds": audit["duration_seconds"],
        "path_dispositions": dispositions,
        "path_dispositions_sha256": sha256_json(dispositions),
    }
    path = storage(root, branch) / "checkpoints" / f"{checkpoint_id}.json"
    record_hash = write_json(path, record)
    print(json_text({**record, "metadata_sha256": record_hash}))
    return 0


def cmd_verify_focused(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    branch = feature_branch(root, config.feature_prefix, args.feature)
    ensure_no_git_operation(root)
    if "focused_verification_gate" not in config.raw:
        raise LifecycleError("Focused verification is not configured")
    checks = config.gate_commands("focused_verification_gate")
    missing_authorizations = sorted(
        {
            check.authorization
            for check in checks
            if check.authorization and check.authorization not in args.authorize
        }
    )
    if missing_authorizations:
        raise LifecycleError(
            "Focused verification requires authorization: "
            + ", ".join(missing_authorizations)
        )

    started_at = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    git_state_before = focused_git_state(root)
    explicitly_included_paths = config.focused_fingerprint_ignored_inputs
    fingerprint_scope = {
        "tracked_files": True,
        "nonignored_untracked_files": True,
        "excluded_directory_names": sorted(_FOCUSED_FINGERPRINT_EXCLUDED_DIRECTORIES),
        "explicit_ignored_inputs": explicitly_included_paths,
    }
    content_fingerprint_before = None
    content_fingerprint_after = None
    content_fingerprint_error = None
    results = []
    try:
        content_fingerprint_before = focused_content_fingerprint(
            root, explicitly_included_paths
        )
    except LifecycleError as error:
        content_fingerprint_error = str(error)

    if content_fingerprint_error is None:
        for check in checks:
            result = run_command(
                root,
                check.argv,
                non_interactive=True,
                capture_execution_error=True,
            )
            if result["execution_error"] is not None:
                result["outcome"] = "execution_error"
            elif result["exit_code"] == 0:
                result["outcome"] = "passed"
            else:
                result["outcome"] = "failed"
            result["authorization"] = check.authorization
            result["output_sha256"] = sha256_json(
                {"stdout": result["stdout"], "stderr": result["stderr"]}
            )
            results.append(result)
        try:
            content_fingerprint_after = focused_content_fingerprint(
                root, explicitly_included_paths
            )
        except LifecycleError as error:
            content_fingerprint_error = str(error)

    git_state_after = focused_git_state(root)
    git_state_changed = git_state_before != git_state_after
    content_fingerprint_changed = (
        None
        if content_fingerprint_before is None or content_fingerprint_after is None
        else content_fingerprint_before["digest"] != content_fingerprint_after["digest"]
    )
    if content_fingerprint_error is not None:
        outcome = "input_fingerprint_error"
    elif git_state_changed:
        outcome = "git_state_changed"
    elif content_fingerprint_changed:
        outcome = "input_content_changed"
    elif any(result["outcome"] == "execution_error" for result in results):
        outcome = "execution_error"
    elif any(result["outcome"] == "failed" for result in results):
        outcome = "failed"
    else:
        outcome = "passed"
    exit_code = (
        2 if outcome == "input_fingerprint_error" else 0 if outcome == "passed" else 1
    )
    receipt_id = uuid.uuid4().hex
    receipt = {
        "schema": 1,
        "repository": str(root),
        "feature": branch,
        "receipt_id": receipt_id,
        "started_at": started_at,
        "ended_at": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": round(time.monotonic() - started, 6),
        "git_state_before": git_state_before,
        "git_state_after": git_state_after,
        "git_state_changed": git_state_changed,
        "content_fingerprint_scope": fingerprint_scope,
        "content_fingerprint_before": content_fingerprint_before,
        "content_fingerprint_after": content_fingerprint_after,
        "content_fingerprint_changed": content_fingerprint_changed,
        "content_fingerprint_error": content_fingerprint_error,
        "commands": results,
        "outcome": outcome,
        "exit_code": exit_code,
    }
    path = storage(root, branch) / "focused-verification" / f"{receipt_id}.json"
    if path.exists():
        raise LifecycleError("Focused verification receipt identifier already exists")
    record_hash = write_json(path, receipt)
    print(
        json_text(
            {
                "feature": branch,
                "receipt_id": receipt_id,
                "receipt_path": str(path),
                "outcome": outcome,
                "exit_code": exit_code,
                "git_state_changed": git_state_changed,
                "content_fingerprint_changed": content_fingerprint_changed,
                "content_fingerprint_error": content_fingerprint_error,
                "commands": [
                    {
                        "argv": result["argv"],
                        "outcome": result["outcome"],
                        "exit_code": result["exit_code"],
                        "output_sha256": result["output_sha256"],
                    }
                    for result in results
                ],
                "metadata_sha256": record_hash,
            }
        )
    )
    return exit_code


def cmd_commit(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    ensure_no_git_operation(root)
    branch = current_branch(root)
    if not branch.startswith(config.feature_prefix):
        raise LifecycleError(
            f"Commit only from a {config.feature_prefix} feature branch"
        )
    if not args.paths:
        raise LifecycleError("At least one --path is required")
    _, checkpoint, handoff = validate_current_handoff(root, config, branch)
    dispositions = validate_stored_dispositions(checkpoint["path_dispositions"])
    existing = run_git(root, ["diff", "--cached", "--quiet"], check=False)
    if existing.returncode != 0:
        raise LifecycleError("Refusing scoped commit with existing staged changes")
    validate_commit_scope(root, args.paths, dispositions)
    validate_formatting_scope(root, args.paths)
    formatting_checks = candidate_formatting_checks(root, args.paths)
    formatting_results = []
    for check in formatting_checks:
        result = run_command(root, [*check.argv, *args.paths])
        formatting_results.append(result)
        if result["exit_code"] != 0:
            print(
                json_text(
                    {
                        "candidate_created": False,
                        "failed_gate": "formatting_gate",
                        "failed_command": [*check.argv, *args.paths],
                        "checks": formatting_results,
                    }
                ),
                file=sys.stderr,
            )
            raise LifecycleError(f"Formatting gate failed: {' '.join(check.argv)}")
    run_git(root, ["add", "--", *args.paths], check=True)
    prepare_index(root)
    staged = run_git(root, ["diff", "--cached", "--quiet"], check=False)
    if staged.returncode == 0:
        raise LifecycleError("No staged changes to commit")
    if staged.returncode != 1:
        raise LifecycleError("Unable to inspect staged changes")
    validate_staged_paths(root, dispositions)

    staged_tree = run_git(root, ["write-tree"]).stdout.strip()
    base_commit = head_commit(root)
    try:
        (
            gate_results,
            failed_command,
            snapshot_error,
            candidate,
            policy_sha256,
            commit_hook,
        ) = run_commit_checks(
            root,
            base_commit,
            staged_tree,
            args.message,
            args.authorize,
            formatting_checks,
        )
    except (GitError, LifecycleError) as error:
        try:
            restore_failed_commit_index(root, base_commit, staged_tree)
        except (GitError, LifecycleError) as recovery_error:
            raise LifecycleError(
                f"{error}; staged candidate was preserved because index recovery "
                f"could not be completed: {recovery_error}"
            ) from error
        raise
    if failed_command is not None:
        restore_failed_commit_index(root, base_commit, staged_tree)
        print(
            json_text(
                {
                    "candidate_created": False,
                    "failed_gate": "commit_gate",
                    "failed_command": failed_command,
                    "formatting_gate": formatting_results,
                    "checks": gate_results,
                    "commit_hook": commit_hook,
                    "index_restored": True,
                }
            ),
            file=sys.stderr,
        )
        raise LifecycleError(f"Commit gate failed: {' '.join(failed_command)}")
    if snapshot_error is not None:
        restore_failed_commit_index(root, base_commit, staged_tree)
        print(
            json_text(
                {
                    "candidate_created": False,
                    "failed_gate": (
                        "commit_hook"
                        if commit_hook is not None and commit_hook["exit_code"] != 0
                        else "commit_gate_snapshot"
                    ),
                    "formatting_gate": formatting_results,
                    "checks": gate_results,
                    "commit_hook": commit_hook,
                    "error": snapshot_error,
                    "index_restored": True,
                }
            ),
            file=sys.stderr,
        )
        raise LifecycleError(snapshot_error)
    if candidate is None or policy_sha256 is None:
        restore_failed_commit_index(root, base_commit, staged_tree)
        raise LifecycleError("Commit verification did not produce a candidate")
    if head_commit(root) != base_commit:
        raise LifecycleError("The feature branch changed during commit verification")
    if run_git(root, ["write-tree"]).stdout.strip() != staged_tree:
        raise LifecycleError("Commit gate changed the staged snapshot")

    try:
        run_git(
            root,
            ["update-ref", f"refs/heads/{branch}", candidate, base_commit],
        )
    except GitError as error:
        try:
            restore_failed_commit_index(root, base_commit, staged_tree)
        except (GitError, LifecycleError) as recovery_error:
            raise LifecycleError(
                f"Candidate reference update failed: {error}; staged candidate was "
                f"preserved because index recovery could not be completed: "
                f"{recovery_error}"
            ) from error
        raise LifecycleError(f"Candidate reference update failed: {error}") from error
    if head_commit(root) != candidate or candidate_tree(root) != staged_tree:
        raise LifecycleError("Created candidate does not match the verified snapshot")
    record = {
        "schema": 1,
        "branch": branch,
        "candidate_commit": candidate,
        "candidate_tree": staged_tree,
        "quality_policy_sha256": policy_sha256,
        "formatting_gate": formatting_results,
        "commit_gate": gate_results,
        "commit_hook": commit_hook,
        "handoff": handoff,
    }
    record_hash = write_json(storage(root, branch) / "commit.json", record)
    print(
        json_text(
            {
                "candidate_commit": candidate,
                "candidate_tree": record["candidate_tree"],
                "branch": branch,
                "formatting_gate": formatting_results,
                "commit_gate": gate_results,
                "commit_hook": commit_hook,
                "metadata_sha256": record_hash,
            }
        )
    )
    return 0


def read_criteria(args: argparse.Namespace) -> tuple[list[str], str]:
    if getattr(args, "criteria_file", None):
        path = Path(args.criteria_file).resolve()
        if not path.is_file():
            raise LifecycleError(f"Acceptance criteria file does not exist: {path}")
        text = path.read_text(encoding="utf-8")
    elif getattr(args, "criteria", None):
        text = args.criteria
    else:
        raise LifecycleError(
            "Acceptance criteria are required via --criteria or --criteria-file"
        )
    criteria = [line for line in text.splitlines() if line.strip()]
    if not criteria:
        raise LifecycleError("Acceptance criteria may not be empty")
    return criteria, sha256_bytes(text.encode("utf-8"))


def validate_review(review: dict[str, object]) -> None:
    required = (
        "schema",
        "branch",
        "base",
        "candidate_commit",
        "candidate_tree",
        "acceptance_criteria",
        "acceptance_criteria_sha256",
        "quality_policy_sha256",
        "ready",
        "evidence_sha256",
    )
    missing = [key for key in required if key not in review]
    if missing:
        raise LifecycleError(
            "Invalid review record; missing fields: " + ", ".join(missing)
        )
    if (
        type(review["schema"]) is not int
        or review["schema"] != 1
        or review["ready"] is not True
    ):
        raise LifecycleError("Review is incomplete or unsuccessful")


def feature_branch(root: Path, prefix: str, feature: str) -> str:
    branch = current_branch(root)
    if branch != branch_name(feature, prefix):
        raise LifecycleError("Feature identifier does not match the current branch")
    return branch


def validate_evidence(
    config: LifecycleConfig, directory: Path, expected: dict[str, object]
) -> dict[str, object]:
    # The local record is a consistency safeguard, not an authenticated signature.
    review = read_json(directory / "review.json")
    evidence = read_json(directory / "evidence.json")
    validate_review(review)
    if review.get("evidence_sha256") != sha256_bytes(
        (directory / "evidence.json").read_bytes()
    ):
        raise LifecycleError("Review and evidence hashes do not match")
    if review.get("quality_policy_sha256") != expected.get(
        "quality_policy_sha256"
    ) or evidence.get("quality_policy_sha256") != expected.get("quality_policy_sha256"):
        raise LifecycleError("Review or evidence quality policy changed")
    for key, value in expected.items():
        if review.get(key) != value or evidence.get(key) != value:
            raise LifecycleError(f"Review or evidence does not match current {key}")
    if review.get("acceptance_criteria") != evidence.get("acceptance_criteria"):
        raise LifecycleError("Review and evidence criteria do not match")
    if (
        type(evidence.get("schema")) is not int
        or evidence.get("schema") != 1
        or evidence.get("passed") is not True
    ):
        raise LifecycleError("Readiness evidence is incomplete or unsuccessful")
    if (
        type(evidence.get("failed_count")) is not int
        or evidence.get("failed_count") != 0
    ):
        raise LifecycleError("Readiness evidence reports failed checks")
    checks = config.gate_commands("readiness_gate")
    results = evidence.get("commands")
    if not isinstance(results, list) or len(results) != len(checks):
        raise LifecycleError("Readiness evidence is missing required checks")
    for check, result in zip(checks, results):
        if (
            not isinstance(result, dict)
            or result.get("argv") != check.argv
            or result.get("exit_code") != 0
            or type(result.get("exit_code")) is not int
            or result.get("authorization") != check.authorization
            or (check.authorization and result.get("authorized") is not True)
            or not all(
                isinstance(result.get(field), str)
                for field in ("stdout", "stderr", "started_at", "ended_at")
            )
            or type(result.get("duration_seconds")) not in (int, float)
            or result["duration_seconds"] < 0
        ):
            raise LifecycleError(
                "Readiness evidence contains a failed or skipped check"
            )
    validate_visual_evidence(
        config.root,
        config,
        str(expected["candidate_commit"]),
        str(expected["candidate_tree"]),
        evidence.get("visual_verification"),
    )
    return review


def validate_architecture_review(
    directory: Path, expected: dict[str, object]
) -> dict[str, object]:
    path = directory / "architecture-review.json"
    record = read_json(path)
    required = (
        "schema",
        "repository",
        "branch",
        "base",
        "candidate_commit",
        "candidate_tree",
        "acceptance_criteria",
        "acceptance_criteria_sha256",
        "quality_policy_sha256",
        "decision",
        "reviewer",
        "reviewed_at",
        "evidence",
        "evidence_sha256",
    )
    missing = [key for key in required if key not in record]
    if missing:
        raise LifecycleError(
            "Invalid architectural review; missing fields: " + ", ".join(missing)
        )
    if type(record["schema"]) is not int or record["schema"] != 1:
        raise LifecycleError("Unsupported architectural review schema")
    if record["decision"] != "accepted":
        raise LifecycleError("Architectural review has not accepted this candidate")
    if not isinstance(record["reviewer"], str) or not record["reviewer"].strip():
        raise LifecycleError("Architectural review reviewer is malformed")
    if not isinstance(record["evidence"], str) or not record["evidence"].strip():
        raise LifecycleError("Architectural review evidence is empty")
    if record["evidence_sha256"] != sha256_bytes(record["evidence"].encode("utf-8")):
        raise LifecycleError("Architectural review evidence hash does not match")
    reviewed_at = record["reviewed_at"]
    if not isinstance(reviewed_at, str):
        raise LifecycleError("Architectural review time is malformed")
    try:
        timestamp = datetime.fromisoformat(reviewed_at)
        if timestamp.tzinfo is None:
            raise ValueError("timezone missing")
    except ValueError as error:
        raise LifecycleError("Architectural review time is malformed") from error
    for key, value in expected.items():
        if record.get(key) != value:
            raise LifecycleError(f"Architectural review does not match current {key}")
    return record


def validate_formatting_scope(root: Path, paths: list[str]) -> None:
    for path in paths:
        selected = root
        for component in Path(path).parts:
            selected /= component
            if selected.is_symlink():
                raise LifecycleError(
                    f"Refusing to format a path through a symbolic link: {path}"
                )


def candidate_formatting_checks(root: Path, paths: list[str]) -> list[Check]:
    config_path = Path(".github/lifecycle.json")
    config_is_in_candidate = any(
        config_path == Path(path) or config_path.is_relative_to(Path(path))
        for path in paths
    )
    if config_is_in_candidate:
        candidate_config = load_config(root)
    else:
        content = run_git(root, ["show", "HEAD:.github/lifecycle.json"]).stdout
        candidate_config = load_config(root, content=content)
    return (
        candidate_config.gate_commands("formatting_gate")
        if "formatting_gate" in candidate_config.raw
        else []
    )


def run_commit_checks(
    root: Path,
    base_commit: str,
    staged_tree: str,
    message: str,
    authorized: list[str],
    formatting_checks: list[Check],
) -> tuple[
    list[dict[str, object]],
    list[str] | None,
    str | None,
    str | None,
    str | None,
    dict[str, object] | None,
]:
    results: list[dict[str, object]] = []
    failed_command = None
    snapshot_error = None
    candidate_commit = None
    policy_sha256 = None
    commit_hook = None
    temporary_root = Path(tempfile.mkdtemp(prefix="eng-lifecycle-verify-"))
    verification_root = temporary_root / "candidate"
    try:
        run_git(
            root,
            ["worktree", "add", "--detach", str(verification_root), base_commit],
        )
    except GitError:
        shutil.rmtree(temporary_root)
        raise
    worktree_registered = True
    try:
        run_git(
            verification_root,
            ["read-tree", "-m", "-u", base_commit, staged_tree],
        )
        try:
            candidate_config = load_config(verification_root)
        except LifecycleError as error:
            snapshot_error = (
                f"Unable to load lifecycle policy from candidate snapshot: {error}"
            )
            candidate_config = None
        if candidate_config is not None:
            candidate_formatting_checks = (
                candidate_config.gate_commands("formatting_gate")
                if "formatting_gate" in candidate_config.raw
                else []
            )
            if [(check.argv, check.authorization) for check in formatting_checks] != [
                (check.argv, check.authorization)
                for check in candidate_formatting_checks
            ]:
                snapshot_error = (
                    "Formatting gate configuration differs from the candidate policy"
                )
            checks = candidate_config.gate_commands("commit_gate")
            missing_authorizations = sorted(
                {
                    check.authorization
                    for check in checks
                    if check.authorization and check.authorization not in authorized
                }
            )
            if missing_authorizations:
                snapshot_error = "Commit gate requires authorization: " + ", ".join(
                    missing_authorizations
                )
            policy_sha256 = sha256_bytes(candidate_config.policy_bytes())
            if snapshot_error is None:
                for check in checks:
                    result = run_command(verification_root, check.argv)
                    results.append(result)
                    if result["exit_code"] != 0:
                        failed_command = check.argv
                        break
                    if head_commit(verification_root) != base_commit:
                        snapshot_error = "Commit verification changed the snapshot HEAD"
                        break
                    if (
                        run_git(verification_root, ["write-tree"]).stdout.strip()
                        != staged_tree
                    ):
                        snapshot_error = "Commit verification changed the verification snapshot index"
                        break
                    changed = run_git(
                        verification_root, ["diff", "--quiet"], check=False
                    )
                    if changed.returncode == 1:
                        snapshot_error = (
                            "Commit verification changed tracked files in its snapshot"
                        )
                        break
                    if changed.returncode != 0:
                        snapshot_error = "Unable to inspect tracked files in the verification snapshot"
                        break
            if snapshot_error is None and failed_command is None:
                hook_command = ["git"]
                hooks_path = run_git(
                    root,
                    ["config", "--path", "--get", "core.hooksPath"],
                    check=False,
                )
                if hooks_path.returncode == 0:
                    configured_path = Path(hooks_path.stdout.rstrip("\n"))
                    if not configured_path.is_absolute():
                        candidate_path = verification_root / configured_path
                        configured_path = (
                            candidate_path
                            if candidate_path.exists()
                            else root / configured_path
                        )
                    hook_command.extend(
                        ["-c", f"core.hooksPath={configured_path.resolve()}"]
                    )
                elif hooks_path.returncode != 1:
                    snapshot_error = "Unable to resolve configured Git hooks path"
                if snapshot_error is None:
                    hook_command.extend(
                        [
                            "commit",
                            "-m",
                            message,
                            "-m",
                            "Co-authored-by: Copilot "
                            "<223556219+Copilot@users.noreply.github.com>",
                        ]
                    )
                    commit_hook = run_command(verification_root, hook_command)
                    if commit_hook["exit_code"] != 0:
                        snapshot_error = "Git commit hook failed in candidate snapshot"
                    else:
                        candidate_commit = head_commit(verification_root)
                        parent = run_git(
                            verification_root, ["rev-parse", "HEAD^"]
                        ).stdout.strip()
                        if parent != base_commit:
                            snapshot_error = (
                                "Temporary candidate does not have the expected base"
                            )
                        elif candidate_tree(verification_root) != staged_tree:
                            snapshot_error = "Git commit hooks changed the verified candidate snapshot"
    finally:
        try:
            run_git(
                root,
                ["worktree", "remove", "--force", str(verification_root)],
            )
        except (GitError, LifecycleError) as error:
            raise LifecycleError(
                "Verification worktree cleanup failed; preserved at "
                f"{verification_root}. Recover with `git worktree remove "
                f"--force {verification_root}` after resolving the cleanup "
                f"error: {error}"
            ) from error
        try:
            shutil.rmtree(temporary_root)
        except OSError as error:
            raise LifecycleError(
                "Unable to remove temporary verification directory "
                f"{temporary_root}: {error}"
            ) from error
    return (
        results,
        failed_command,
        snapshot_error,
        candidate_commit,
        policy_sha256,
        commit_hook,
    )


def restore_failed_commit_index(root: Path, base_commit: str, staged_tree: str) -> None:
    if head_commit(root) != base_commit:
        raise LifecycleError(
            "Feature branch moved during verification; preserving staged candidate"
        )
    if run_git(root, ["write-tree"]).stdout.strip() != staged_tree:
        raise LifecycleError(
            "Staged candidate changed during verification; preserving staged changes"
        )
    run_git(root, ["read-tree", base_commit])


def cmd_review(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    branch = feature_branch(root, config.feature_prefix, args.feature)
    ensure_no_git_operation(root)
    ensure_clean(root)
    _, _, handoff = validate_current_handoff(root, config, branch)
    candidate = head_commit(root)
    tree = candidate_tree(root)
    criteria, criteria_hash = read_criteria(args)
    policy_hash = sha256_bytes(config.policy_bytes())
    reuse_context_before = readiness_reuse_context(root, config)

    directory = storage(root, branch)
    write_json(directory / "review.json", {"schema": 1, "ready": False})
    results = []
    for check in config.gate_commands("readiness_gate"):
        if check.authorization and check.authorization not in args.authorize:
            result = {
                "argv": check.argv,
                "exit_code": None,
                "authorization": check.authorization,
                "authorized": False,
                "error": "Special authorization required",
            }
        else:
            result = run_command(root, check.argv)
            result["authorization"] = check.authorization
            result["authorized"] = True
        results.append(result)
    visual_result = run_visual_verification(root, config, candidate, tree)
    failed = [result for result in results if result["exit_code"] != 0]
    if visual_result["status"] == "failed":
        failed.append({"gate": "visual_verification_gate"})
    ensure_no_git_operation(root)
    ensure_clean(root)
    reuse_context_after = readiness_reuse_context(root, config)
    if (
        current_branch(root) != branch
        or head_commit(root) != candidate
        or candidate_tree(root) != tree
        or sha256_bytes(load_config(root).policy_bytes()) != policy_hash
        or read_criteria(args)[1] != criteria_hash
    ):
        raise LifecycleError(
            "Candidate, criteria, or policy changed during readiness checks"
        )
    if reuse_context_before.get("reusable") is not True:
        recorded_reuse_context = reuse_context_before
    elif reuse_context_before == reuse_context_after:
        recorded_reuse_context = reuse_context_after
    else:
        recorded_reuse_context = {
            "reusable": False,
            "reason": "context-changed-during-readiness",
        }

    evidence = {
        "schema": 1,
        "repository": str(root),
        "branch": branch,
        "base": config.base,
        "candidate_commit": candidate,
        "candidate_tree": tree,
        "acceptance_criteria_sha256": criteria_hash,
        "acceptance_criteria": criteria,
        "quality_policy_sha256": policy_hash,
        "commands": results,
        "visual_verification": visual_result,
        "readiness_reuse_context": recorded_reuse_context,
        "handoff": handoff,
        "passed": not failed,
        "failed_count": len(failed),
    }
    evidence_hash = write_json(directory / "evidence.json", evidence)
    review = {
        "schema": 1,
        "repository": str(root),
        "branch": branch,
        "base": config.base,
        "candidate_commit": candidate,
        "candidate_tree": tree,
        "acceptance_criteria_sha256": criteria_hash,
        "acceptance_criteria": criteria,
        "quality_policy_sha256": policy_hash,
        "ready": not failed,
        "evidence_sha256": evidence_hash,
        "handoff": handoff,
    }
    review_hash = write_json(directory / "review.json", review)
    print(
        json_text(
            {
                "candidate_commit": candidate,
                "candidate_tree": tree,
                "acceptance_criteria_count": len(criteria),
                "ready": not failed,
                "failed_count": len(failed),
                "quality_policy_sha256": policy_hash,
                "visual_verification_status": visual_result["status"],
                "visual_verification_error": visual_result.get("error"),
                "acceptance_criteria_sha256": criteria_hash,
                "review_packet_sha256": review_hash,
                "evidence_sha256": evidence_hash,
            }
        )
    )
    return 0 if not failed else 1


def cmd_architecture_review(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    branch = feature_branch(root, config.feature_prefix, args.feature)
    ensure_no_git_operation(root)
    ensure_clean(root)
    _, _, handoff = validate_current_handoff(root, config, branch)
    candidate = head_commit(root)
    tree = candidate_tree(root)
    criteria, criteria_hash = read_criteria(args)
    policy_hash = sha256_bytes(config.policy_bytes())
    directory = storage(root, branch)
    expected: dict[str, object] = {
        "repository": str(root),
        "branch": branch,
        "base": config.base,
        "candidate_commit": candidate,
        "candidate_tree": tree,
        "acceptance_criteria_sha256": criteria_hash,
        "acceptance_criteria": criteria,
        "quality_policy_sha256": policy_hash,
    }
    validate_evidence(config, directory, expected)
    reviewer = args.reviewer.strip()
    evidence = args.evidence.strip()
    if not reviewer:
        raise LifecycleError("Architectural review reviewer may not be empty")
    if not evidence:
        raise LifecycleError("Architectural review evidence may not be empty")
    record = {
        **expected,
        "schema": 1,
        "decision": args.decision,
        "reviewer": reviewer,
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "evidence": evidence,
        "evidence_sha256": sha256_bytes(evidence.encode("utf-8")),
        "handoff": handoff,
    }
    review_hash = write_json(directory / "architecture-review.json", record)
    print(
        json_text(
            {
                "candidate_commit": candidate,
                "candidate_tree": tree,
                "decision": args.decision,
                "architectural_review_sha256": review_hash,
            }
        )
    )
    return 0


def validate_approval_record(record: dict[str, object]) -> None:
    required = (
        "schema",
        "approved",
        "approved_at",
        "message",
        "repository",
        "branch",
        "base",
        "candidate_commit",
        "candidate_tree",
        "acceptance_criteria",
        "acceptance_criteria_sha256",
        "quality_policy_sha256",
        "review_packet_sha256",
        "evidence_sha256",
        "architectural_review_sha256",
    )
    missing = [key for key in required if key not in record]
    if missing:
        raise LifecycleError(
            "Invalid approval record; missing fields: " + ", ".join(missing)
        )
    if type(record["schema"]) is not int or record["schema"] != 2:
        raise LifecycleError("Unsupported approval record schema")
    if record["approved"] is not True:
        raise LifecycleError("Approval record is not approved")
    if record["message"] != "APPROVED":
        raise LifecycleError("Approval record message is not APPROVED")
    criteria = record["acceptance_criteria"]
    if (
        not isinstance(criteria, list)
        or not criteria
        or not all(isinstance(item, str) and item.strip() for item in criteria)
    ):
        raise LifecycleError(
            "Invalid approval record; acceptance criteria are malformed"
        )
    string_fields = (
        "approved_at",
        "repository",
        "branch",
        "base",
        "candidate_commit",
        "candidate_tree",
        "acceptance_criteria_sha256",
        "quality_policy_sha256",
        "review_packet_sha256",
        "evidence_sha256",
        "architectural_review_sha256",
    )
    if any(not isinstance(record[field], str) for field in string_fields):
        raise LifecycleError("Invalid approval record; string fields are malformed")
    timestamp = record["approved_at"]
    if not isinstance(timestamp, str):
        raise LifecycleError("Invalid approval record; malformed approval time")
    try:
        approved_at = datetime.fromisoformat(timestamp)
        if approved_at.tzinfo is None:
            raise ValueError("timezone missing")
    except ValueError as error:
        raise LifecycleError(
            "Invalid approval record; malformed approval time"
        ) from error
    hash_fields = (
        "candidate_commit",
        "candidate_tree",
        "acceptance_criteria_sha256",
        "quality_policy_sha256",
        "review_packet_sha256",
        "evidence_sha256",
        "architectural_review_sha256",
    )
    import re

    for field in hash_fields:
        value = record[field]
        if field in ("candidate_commit", "candidate_tree"):
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", str(value)):
            raise LifecycleError(f"Invalid approval record; malformed {field}")
    if "handoff" in record:
        handoff = record["handoff"]
        if (
            not isinstance(handoff, dict)
            or not isinstance(handoff.get("checkpoint_id"), str)
            or not re.fullmatch(r"[0-9a-f]{32}", handoff["checkpoint_id"])
            or not isinstance(handoff.get("workspace_audit_id"), str)
            or not re.fullmatch(r"[0-9a-f]{32}", handoff["workspace_audit_id"])
            or type(handoff.get("path_disposition_count")) is not int
            or handoff["path_disposition_count"] < 0
        ):
            raise LifecycleError(
                "Invalid approval record; workspace handoff is malformed"
            )
    if "visual_baseline_update" in record:
        update = record["visual_baseline_update"]
        if (
            not isinstance(update, dict)
            or set(update)
            != {
                "candidate_commit",
                "version",
                "manifest_sha256",
                "evidence_sha256",
            }
            or update.get("candidate_commit") != record["candidate_commit"]
            or not isinstance(update.get("version"), str)
            or not update["version"].strip()
            or any(
                not isinstance(update.get(field), str)
                or not re.fullmatch(r"[0-9a-f]{64}", update[field])
                for field in ("manifest_sha256", "evidence_sha256")
            )
        ):
            raise LifecycleError(
                "Invalid approval record; visual baseline update is malformed"
            )


def cmd_approve(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    if args.message != "APPROVED":
        raise LifecycleError("Approval message must be exactly APPROVED")
    branch = feature_branch(root, config.feature_prefix, args.feature)
    ensure_no_git_operation(root)
    candidate = head_commit(root)
    tree = candidate_tree(root)
    criteria, criteria_hash = read_criteria(args)
    policy_hash = sha256_bytes(config.policy_bytes())
    directory = storage(root, branch)
    expected: dict[str, object] = {
        "repository": str(root),
        "branch": branch,
        "base": config.base,
        "candidate_commit": candidate,
        "candidate_tree": tree,
        "acceptance_criteria": criteria,
        "acceptance_criteria_sha256": criteria_hash,
        "quality_policy_sha256": policy_hash,
    }
    validate_evidence(config, directory, expected)
    validate_architecture_review(directory, expected)
    ensure_clean(root)
    _, _, handoff = validate_current_handoff(root, config, branch)

    review_bytes = (directory / "review.json").read_bytes()
    evidence_bytes = (directory / "evidence.json").read_bytes()
    architecture_review_bytes = (directory / "architecture-review.json").read_bytes()
    record = {
        "schema": 2,
        "approved": True,
        "approved_at": datetime.now(timezone.utc).isoformat(),
        "message": "APPROVED",
        "repository": str(root),
        "branch": branch,
        "base": config.base,
        "candidate_commit": candidate,
        "candidate_tree": tree,
        "acceptance_criteria": criteria,
        "acceptance_criteria_sha256": criteria_hash,
        "quality_policy_sha256": policy_hash,
        "review_packet_sha256": sha256_bytes(review_bytes),
        "evidence_sha256": sha256_bytes(evidence_bytes),
        "architectural_review_sha256": sha256_bytes(architecture_review_bytes),
        "handoff": handoff,
    }
    evidence = read_json(directory / "evidence.json")
    visual = evidence.get("visual_verification")
    if isinstance(visual, dict) and visual.get("status") == "baseline_update":
        baseline = visual.get("baseline")
        if not isinstance(baseline, dict):
            raise LifecycleError("Baseline update evidence is malformed")
        record["visual_baseline_update"] = {
            "candidate_commit": candidate,
            "version": baseline.get("version"),
            "manifest_sha256": baseline.get("manifest_sha256"),
            "evidence_sha256": sha256_bytes(evidence_bytes),
        }
    approval_hash = write_json(directory / "approval.json", record)
    print(
        json_text(
            {
                "approved": True,
                "candidate_commit": candidate,
                "candidate_tree": tree,
                "approval_record_sha256": approval_hash,
            }
        )
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    root = repository_root(Path(args.repo))
    config = load_config(root)
    branch = feature_branch(root, config.feature_prefix, args.feature)
    directory = storage(root, branch)
    approval_path = directory / "approval.json"
    if not approval_path.is_file():
        print(
            json_text(
                {"approved": False, "valid": False, "reason": "no approval record"}
            )
        )
        return 1
    try:
        record = read_json(approval_path)
        validate_approval_record(record)
    except LifecycleError as error:
        print(json_text({"approved": False, "valid": False, "reason": str(error)}))
        return 1

    reasons = []
    candidate = head_commit(root)
    tree = candidate_tree(root)
    dirty = dirty_porcelain(root)
    try:
        ensure_no_git_operation(root)
        criteria, criteria_hash = read_criteria(args)
        expected: dict[str, object] = {
            "repository": str(root),
            "branch": branch,
            "base": config.base,
            "candidate_commit": candidate,
            "candidate_tree": tree,
            "acceptance_criteria": criteria,
            "acceptance_criteria_sha256": criteria_hash,
            "quality_policy_sha256": sha256_bytes(config.policy_bytes()),
        }
        if record.get("quality_policy_sha256") != expected["quality_policy_sha256"]:
            raise LifecycleError("Approval quality policy changed")
        for key, value in expected.items():
            if record.get(key) != value:
                raise LifecycleError(f"Approval does not match current {key}")
        validate_current_handoff(root, config, branch)
        if dirty:
            raise LifecycleError("worktree is dirty")
        validate_evidence(
            config, directory, {**expected, "acceptance_criteria": criteria}
        )
        validate_architecture_review(
            directory, {**expected, "acceptance_criteria": criteria}
        )
        architecture_review_hash = sha256_bytes(
            (directory / "architecture-review.json").read_bytes()
        )
        if record.get("architectural_review_sha256") != architecture_review_hash:
            raise LifecycleError("Approval does not match current architectural review")
    except (LifecycleError, GitError, OSError, UnicodeError) as error:
        reasons.append(str(error))

    result = {
        "approved": not reasons,
        "valid": not reasons,
        "branch": branch,
        "candidate_commit": candidate,
        "candidate_tree": tree,
        "approval_record": str(approval_path),
        "reasons": reasons,
    }
    print(json_text(result))
    return 0 if not reasons else 1


def cmd_integrate(args: argparse.Namespace) -> int:
    from .integration import integrate

    root = repository_root(Path(args.repo))
    config = load_config(root)
    branch = branch_name(args.feature, config.feature_prefix)
    ensure_no_git_operation(root)
    if args.command == "resume" and current_branch(root) != branch:
        audit = audit_workspaces(root)
        required, feature_paths = required_handoff_paths(root, config.base, audit)
        validate_handoff(
            required,
            feature_paths,
            latest_checkpoint(root, branch),
        )
    else:
        branch = feature_branch(root, config.feature_prefix, args.feature)
        validate_current_handoff(root, config, branch)
    return integrate(args)


def cmd_project_reconcile(args: argparse.Namespace) -> int:
    from .integration import project_reconciliation

    root = repository_root(Path(args.repo))
    result = project_reconciliation(root, args.owner, args.number)
    print(json_text(result))
    return 0


def cmd_workspace_audit(args: argparse.Namespace) -> int:
    result = workspace_audit(Path(args.repo), [Path(path) for path in args.workspaces])
    print(json_text(result))
    return 0 if result["complete"] else 1


def cmd_verify_protection(args: argparse.Namespace) -> int:
    from .integration import origin_repository, verify_branch_protection

    root = repository_root(Path(args.repo))
    config = load_config(root)
    report = verify_branch_protection(root, origin_repository(root), config)
    print(json_text(report))
    return 1 if report["status"] == "exception" else 0


def cmd_observability_summary(args: argparse.Namespace) -> int:
    from .observability import summary

    try:
        print(json_text(summary()))
    except (
        OSError,
        ValueError,
        TypeError,
        UnicodeError,
        json.JSONDecodeError,
    ) as error:
        raise LifecycleError(
            f"Unable to read observability evidence: {error}"
        ) from error
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="eng-lifecycle")
    sub = parser.add_subparsers(dest="command", required=True)

    start = sub.add_parser("start")
    start.add_argument("--repo", default=".")
    start.set_defaults(handler=cmd_start)

    commit = sub.add_parser("commit")
    commit.add_argument("--repo", default=".")
    commit.add_argument("--message", required=True)
    commit.add_argument("--path", dest="paths", action="append", default=[])
    commit.add_argument("--authorize", action="append", default=[])
    commit.set_defaults(handler=cmd_commit)

    review = sub.add_parser("review")
    review.add_argument("--repo", default=".")
    review.add_argument("--feature", required=True)
    criteria = review.add_mutually_exclusive_group(required=True)
    criteria.add_argument("--criteria")
    criteria.add_argument("--criteria-file")
    review.add_argument("--authorize", action="append", default=[])
    review.set_defaults(handler=cmd_review)

    approve = sub.add_parser("approve")
    approve.add_argument("--repo", default=".")
    approve.add_argument("--feature", required=True)
    approve.add_argument("--message", required=True)
    criteria = approve.add_mutually_exclusive_group(required=True)
    criteria.add_argument("--criteria")
    criteria.add_argument("--criteria-file")
    approve.set_defaults(handler=cmd_approve)

    status = sub.add_parser("status")
    status.add_argument("--repo", default=".")
    status.add_argument("--feature", required=True)
    criteria = status.add_mutually_exclusive_group(required=True)
    criteria.add_argument("--criteria")
    criteria.add_argument("--criteria-file")
    status.set_defaults(handler=cmd_status)

    continue_feature = sub.add_parser("continue")
    continue_feature.add_argument("--repo", default=".")
    continue_feature.add_argument("--feature", required=True)
    continue_feature.set_defaults(handler=cmd_continue)

    execution_status = sub.add_parser("execution-status")
    execution_status.add_argument("--repo", default=".")
    execution_status.add_argument("--feature", required=True)
    execution_status.set_defaults(handler=cmd_execution_status)

    observability_summary = sub.add_parser(
        "observability-summary", help="Summarize locally preserved evidence"
    )
    observability_summary.add_argument("--repo", default=".")
    observability_summary.set_defaults(handler=cmd_observability_summary)

    checkpoint = sub.add_parser("checkpoint")
    checkpoint.add_argument("--repo", default=".")
    checkpoint.add_argument("--feature", required=True)
    checkpoint.add_argument("--completed", action="append", default=[])
    checkpoint.add_argument("--remaining", action="append", default=[])
    checkpoint.add_argument("--blocker", action="append", default=[])
    checkpoint.add_argument(
        "--path-disposition",
        action="append",
        default=[],
        help=(
            "JSON object with worktree, path, task, disposition, and reason; "
            "repeat once per changed or planned output path"
        ),
    )
    checkpoint.add_argument("--next-action", required=True)
    checkpoint.set_defaults(handler=cmd_checkpoint)

    verify_focused = sub.add_parser("verify-focused")
    verify_focused.add_argument("--repo", default=".")
    verify_focused.add_argument("--feature", required=True)
    verify_focused.add_argument("--authorize", action="append", default=[])
    verify_focused.set_defaults(handler=cmd_verify_focused)

    verify_protection = sub.add_parser("verify-protection")
    verify_protection.add_argument("--repo", default=".")
    verify_protection.set_defaults(handler=cmd_verify_protection)

    project_reconcile = sub.add_parser(
        "project-reconcile",
        help="Collect and mechanically reconcile a GitHub organization Project",
    )
    project_reconcile.add_argument("--repo", default=".")
    project_reconcile.add_argument("--owner", required=True)
    project_reconcile.add_argument("--number", type=int, required=True)
    project_reconcile.set_defaults(handler=cmd_project_reconcile)

    workspace_audit_parser = sub.add_parser(
        "workspace-audit",
        help="Collect a read-only inventory of repositories and their Git worktrees",
    )
    workspace_audit_parser.add_argument("--repo", default=".")
    workspace_audit_parser.add_argument(
        "--workspace", dest="workspaces", action="append", required=True
    )
    workspace_audit_parser.set_defaults(handler=cmd_workspace_audit)

    architecture_review = sub.add_parser("architecture-review")
    architecture_review.add_argument("--repo", default=".")
    architecture_review.add_argument("--feature", required=True)
    criteria = architecture_review.add_mutually_exclusive_group(required=True)
    criteria.add_argument("--criteria")
    criteria.add_argument("--criteria-file")
    architecture_review.add_argument(
        "--decision", choices=("accepted", "changes-requested"), required=True
    )
    architecture_review.add_argument("--reviewer", required=True)
    architecture_review.add_argument("--evidence", required=True)
    architecture_review.set_defaults(handler=cmd_architecture_review)

    for name in ("integrate", "resume"):
        command = sub.add_parser(name)
        command.add_argument("--repo", default=".")
        command.add_argument("--feature", required=True)
        criteria = command.add_mutually_exclusive_group(required=True)
        criteria.add_argument("--criteria")
        criteria.add_argument("--criteria-file")
        command.add_argument("--authorize", action="append", default=[])
        command.set_defaults(handler=cmd_integrate)

    return parser


_INSTRUMENTED_COMMANDS = frozenset(
    {
        "continue",
        "checkpoint",
        "commit",
        "review",
        "architecture-review",
        "approve",
        "status",
        "integrate",
        "resume",
        "workspace-audit",
    }
)


def execution_feature(root: Path, args: argparse.Namespace) -> str | None:
    feature = getattr(args, "feature", None)
    if not feature:
        branch = run_git(
            root,
            ["symbolic-ref", "--short", "-q", "HEAD"],
            check=False,
        )
        if branch.returncode == 0:
            feature = branch.stdout.strip()
        elif branch.returncode == 1:
            feature = None
        else:
            raise LifecycleError(
                "Unable to identify the branch for execution telemetry"
            )
    return feature


def record_execution_event(
    args: argparse.Namespace,
    started_at: str,
    started: float,
    exit_code: int,
    error: str | None,
) -> None:
    root = repository_root(Path(args.repo))
    feature = execution_feature(root, args)
    event_id = getattr(args, "execution_id", None)
    if not isinstance(event_id, str) or not event_id:
        event_id = uuid4().hex
    ended_at = datetime.now(timezone.utc).isoformat()
    event = {
        "schema": 1,
        "event_id": event_id,
        "execution_id": event_id,
        "command": args.command,
        "repository": str(root),
        "feature": feature,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": round(time.monotonic() - started, 6),
        "outcome": "succeeded" if exit_code == 0 else "failed",
        "exit_code": exit_code,
        "error": error,
    }
    integration_id = getattr(args, "integration_id", None)
    candidate_commit = getattr(args, "candidate_commit", None)
    if isinstance(integration_id, str) and integration_id:
        event["integration_id"] = integration_id
    if isinstance(candidate_commit, str) and candidate_commit:
        event["candidate_commit"] = candidate_commit
    write_json(
        git_dir(root) / "engineering-lifecycle-events" / f"{event_id}.json",
        event,
    )


def execute(args: argparse.Namespace, started_at: str, started: float) -> int:
    error_message = None
    try:
        result = args.handler(args)
    except (LifecycleError, GitError, OSError, UnicodeError) as error:
        result = 2
        error_message = str(error)

    if args.command in _INSTRUMENTED_COMMANDS:
        try:
            record_execution_event(args, started_at, started, result, error_message)
        except (LifecycleError, GitError, OSError, UnicodeError) as error:
            print(
                f"ERROR: Failed to record lifecycle execution event: {error}",
                file=sys.stderr,
            )
            if error_message is not None:
                print(f"ERROR: {error_message}", file=sys.stderr)
            return 2
    if error_message is not None:
        print(f"ERROR: {error_message}", file=sys.stderr)
    return result


def collect_observability(
    root: Path, feature: str | None, execution_id: str, boundary: str
) -> None:
    try:
        settings = load_config(root).raw.get("observability")
        if settings is None or settings == {"enabled": False}:
            return
        if (
            not isinstance(settings, dict)
            or settings.get("enabled") is not True
            or set(settings) - {"enabled", "scan_local_sessions"}
            or type(settings.get("scan_local_sessions", False)) is not bool
        ):
            raise ValueError("invalid observability configuration")
        command = [
            sys.executable,
            "-m",
            "eng_lifecycle.observability_worker",
            "enqueue",
            "--repo",
            str(root),
            "--git-directory",
            str(git_dir(root)),
            "--execution-id",
            execution_id,
            "--boundary",
            boundary,
        ]
        if feature:
            command.extend(["--feature", feature])
        if settings.get("scan_local_sessions"):
            if os.environ.get("ENG_OBSERVABILITY_SCAN_LOCAL_SESSIONS") == "1":
                command.append("--scan-local-sessions")
            else:
                print(
                    "WARNING: local session scanning is not enabled by the user",
                    file=sys.stderr,
                )
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=0.4, check=False
        )
        if result.stderr:
            print(f"WARNING: {result.stderr.strip()}", file=sys.stderr)
        if result.returncode != 0 and not result.stderr:
            print(
                "WARNING: observability collector failed without diagnostics",
                file=sys.stderr,
            )
    except subprocess.TimeoutExpired:
        print(
            "WARNING: observability collection timed out and is incomplete",
            file=sys.stderr,
        )
    except (LifecycleError, GitError, OSError, UnicodeError, ValueError) as error:
        print(
            f"WARNING: observability collection unavailable: {error}", file=sys.stderr
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    started_at = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    if args.command not in _INSTRUMENTED_COMMANDS:
        return execute(args, started_at, started)
    args.execution_id = uuid4().hex
    try:
        root = repository_root(Path(args.repo))
        feature = execution_feature(root, args)
        with monitor_execution(
            git_dir(root), args.execution_id, args.command, root, feature, started_at
        ):
            collect_observability(root, feature, args.execution_id, "before")
            try:
                return execute(args, started_at, started)
            finally:
                collect_observability(root, feature, args.execution_id, "after")
    except (LifecycleError, GitError, OSError, UnicodeError) as error:
        print(f"ERROR: Failed to monitor lifecycle execution: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
