from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime, timezone
from pathlib import Path
from typing import Any

from .config import LifecycleError

try:
    import fcntl
except ImportError:
    fcntl = None


_active_execution: ContextVar[tuple[Path, dict[str, Any]] | None] = ContextVar(
    "active_execution", default=None
)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_json(value: Any) -> str:
    data = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return sha256_bytes(data)


def feature_storage_dir(repo_git_dir: Path, feature: str) -> Path:
    feature_hash = sha256_bytes(feature.encode("utf-8"))[:16]
    return repo_git_dir / "engineering-lifecycle" / feature_hash


@contextmanager
def monitor_execution(
    repo_git_dir: Path,
    execution_id: str,
    command: str,
    repository: Path,
    feature: str | None,
    started_at: str,
) -> Iterator[None]:
    directory = repo_git_dir / "engineering-lifecycle-running"
    directory.mkdir(parents=True, exist_ok=True)
    record_path = directory / f"{execution_id}.json"
    lock_path = directory / f"{execution_id}.lock"
    with lock_path.open("x", encoding="utf-8") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        else:
            print(
                "WARNING: Lifecycle execution liveness monitoring is unavailable "
                "on this platform.",
                file=sys.stderr,
            )
        record = {
            "schema": 1,
            "execution_id": execution_id,
            "command": command,
            "repository": str(repository),
            "feature": feature,
            "started_at": started_at,
            "coordinator_pid": os.getpid(),
            "child": None,
        }
        write_json(record_path, record)
        token = _active_execution.set((record_path, record))
        try:
            yield
        finally:
            _active_execution.reset(token)


def observe_child(pid: int | None) -> None:
    active = _active_execution.get()
    if active is not None:
        record_path, record = active
        record["child"] = (
            {"pid": pid, "observed_at": datetime.now(UTC).isoformat()}
            if pid is not None
            else None
        )
        write_json(record_path, record)


def unfinished_executions(
    repo_git_dir: Path, feature: str, current_execution_id: str | None
) -> list[dict[str, Any]]:
    directory = repo_git_dir / "engineering-lifecycle-running"
    events = repo_git_dir / "engineering-lifecycle-events"
    executions = []
    for path in sorted(directory.glob("*.json")):
        execution_id = path.stem
        if execution_id == current_execution_id or (events / path.name).exists():
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise LifecycleError(
                f"Invalid lifecycle execution record: {path}"
            ) from error
        if not isinstance(record, dict) or record.get("execution_id") != execution_id:
            raise LifecycleError(f"Invalid lifecycle execution record: {path}")
        if record.get("feature") != feature:
            continue
        child = record.get("child")
        child_liveness = None
        if child is not None:
            if (
                not isinstance(child, dict)
                or type(child.get("pid")) is not int
                or child["pid"] <= 0
            ):
                raise LifecycleError(f"Invalid lifecycle child process record: {path}")
            if os.name != "posix":
                child_liveness = "unknown"
            else:
                try:
                    os.kill(child["pid"], 0)
                except ProcessLookupError:
                    child_liveness = "not_found"
                except PermissionError:
                    child_liveness = "permission_denied"
                else:
                    child_liveness = "present_or_reused"
        with (directory / f"{execution_id}.lock").open("r+", encoding="utf-8") as lock:
            if fcntl is None:
                classification = "liveness_unknown"
            else:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    classification = "running"
                else:
                    classification = "interrupted_or_completion_unrecorded"
                    fcntl.flock(lock, fcntl.LOCK_UN)
        if not (events / path.name).exists():
            executions.append(
                {
                    **record,
                    "classification": classification,
                    "child_liveness": child_liveness,
                }
            )
    return executions


def run_command(
    cwd: Path,
    argv: list[str],
    *,
    non_interactive: bool = False,
    capture_execution_error: bool = False,
) -> dict[str, Any]:
    started = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat()
    execution_error = None
    try:
        process = subprocess.Popen(
            argv,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            stdin=subprocess.DEVNULL if non_interactive else None,
        )
    except OSError as error:
        exit_code = None if capture_execution_error else 127
        stdout = ""
        stderr = str(error)
        execution_error = str(error)
    else:
        with process:
            observe_child(process.pid)
            stdout, stderr = process.communicate()
            exit_code = process.returncode
            observe_child(None)
    result = {
        "argv": argv,
        "started_at": started_at,
        "ended_at": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": round(time.monotonic() - started, 6),
        "exit_code": exit_code,
        "stdout": stdout,
        "stderr": stderr,
    }
    if capture_execution_error:
        result["execution_error"] = execution_error
    return result


def write_json(path: Path, value: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False).encode(
        "utf-8"
    )
    descriptor, temporary = tempfile.mkstemp(prefix=".lifecycle-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return sha256_bytes(encoded)
