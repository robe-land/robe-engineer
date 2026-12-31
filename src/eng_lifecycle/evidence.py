from __future__ import annotations

import hashlib
import json
import math
import os
import re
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


def valid_timestamp(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        timestamp = datetime.fromisoformat(value)
        return timestamp.tzinfo is not None and timestamp.utcoffset() is not None
    except (ValueError, OverflowError):
        return False


def valid_running_record(record: object, execution_id: str, repository: Path) -> bool:
    if not isinstance(record, dict):
        return False
    feature = record.get("feature")
    child = record.get("child")
    return (
        re.fullmatch(r"[0-9a-f]{32}", execution_id) is not None
        and type(record.get("schema")) is int
        and record["schema"] == 1
        and record.get("execution_id") == execution_id
        and isinstance(record.get("command"), str)
        and bool(record["command"].strip())
        and record.get("repository") == str(repository)
        and "feature" in record
        and (feature is None or (isinstance(feature, str) and bool(feature.strip())))
        and valid_timestamp(record.get("started_at"))
        and type(record.get("coordinator_pid")) is int
        and record["coordinator_pid"] > 0
        and "child" in record
        and (
            child is None
            or (
                isinstance(child, dict)
                and type(child.get("pid")) is int
                and 0 < child["pid"] <= 2**31 - 1
                and valid_timestamp(child.get("observed_at"))
            )
        )
    )


def completion_event_status(
    path: Path, record: dict[str, Any]
) -> tuple[bool, str | None]:
    try:
        event = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False, None
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        return False, f"Cannot read completion event {path}: {error}"
    if not isinstance(event, dict):
        return False, f"Invalid completion event: {path}"
    duration = event.get("duration_seconds")
    exit_code = event.get("exit_code")
    if not (
        type(event.get("schema")) is int
        and event["schema"] == 1
        and event.get("event_id") == record["execution_id"]
        and event.get("execution_id") == record["execution_id"]
        and all(
            key in event and event[key] == record[key]
            for key in ("command", "repository", "feature", "started_at")
        )
        and valid_timestamp(event.get("ended_at"))
        and type(duration) in (int, float)
        and (type(duration) is int or math.isfinite(duration))
        and duration >= 0
        and type(exit_code) is int
        and event.get("outcome") == ("succeeded" if exit_code == 0 else "failed")
        and (event.get("error") is None or isinstance(event["error"], str))
        and "error" in event
    ):
        return False, f"Invalid or mismatched completion event: {path}"
    return True, None


def unfinished_executions(
    repo_git_dir: Path,
    repository: Path,
    feature: str,
    current_execution_id: str | None,
) -> list[dict[str, Any]]:
    directory = repo_git_dir / "engineering-lifecycle-running"
    events = repo_git_dir / "engineering-lifecycle-events"
    executions = []
    try:
        paths = sorted(path for path in directory.iterdir() if path.match("*.json"))
    except FileNotFoundError:
        return executions
    for path in paths:
        execution_id = path.stem
        if execution_id == current_execution_id:
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError, RecursionError) as error:
            executions.append(
                {
                    "execution_id": execution_id,
                    "classification": "invalid_running_record",
                    "error": f"Cannot read lifecycle execution record {path}: {error}",
                }
            )
            continue
        if not valid_running_record(record, execution_id, repository):
            recorded_feature = (
                record.get("feature") if isinstance(record, dict) else None
            )
            if (
                isinstance(recorded_feature, str)
                and recorded_feature.strip()
                and recorded_feature != feature
            ):
                continue
            executions.append(
                {
                    "execution_id": execution_id,
                    "classification": "invalid_running_record",
                    "error": f"Invalid lifecycle execution record: {path}",
                }
            )
            continue
        if record["feature"] != feature:
            continue
        completed, completion_error = completion_event_status(
            events / path.name, record
        )
        if completed:
            continue
        child = record.get("child")
        child_liveness = None
        if child is not None:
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
        lock_path = directory / f"{execution_id}.lock"
        try:
            with lock_path.open("r+", encoding="utf-8") as lock:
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
        except OSError as error:
            executions.append(
                {
                    **record,
                    "classification": "invalid_lock",
                    "error": f"Cannot inspect lifecycle execution lock {lock_path}: {error}",
                }
            )
            continue
        completed, completion_error = completion_event_status(
            events / path.name, record
        )
        if completed:
            continue
        execution = {
            **record,
            "classification": classification,
            "child_liveness": child_liveness,
        }
        if completion_error is not None:
            execution["classification"] = "invalid_completion_event"
            execution["coordinator_liveness"] = classification
            execution["error"] = completion_error
        executions.append(execution)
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
            try:
                observe_child(process.pid)
            finally:
                # Drain pipes even if recording the child fails.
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
