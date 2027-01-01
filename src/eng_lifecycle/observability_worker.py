from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from . import observability
from .config import load_config
from .evidence import valid_timestamp

_MAX_QUEUE_ENTRIES_PER_LOOKUP = 128
_MAX_REQUESTS_PER_DRAIN = 4
_COLLECTION_SECONDS = 2.0
_SESSION_SLICE_SECONDS = 1.0
_SESSION_DISCOVERY_SECONDS = 0.25


def _lock_file(root: Path, name: str) -> int:
    path = root / name
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        observability._private_file(path)
    except (OSError, ValueError):
        os.close(descriptor)
        raise
    return descriptor


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _directory_has_requests(directory: Path) -> bool:
    with os.scandir(directory) as entries:
        for index, entry in enumerate(entries):
            if entry.name.endswith(".json"):
                return True
            if index + 1 >= _MAX_QUEUE_ENTRIES_PER_LOOKUP:
                return True
    return False


def _rotate_retry_queue(retry: Path, retry_next: Path) -> None:
    if _directory_has_requests(retry):
        return
    examined = 0
    with os.scandir(retry_next) as entries:
        for entry in entries:
            examined += 1
            if entry.name.endswith(".json"):
                os.replace(entry.path, retry / entry.name)
            if examined >= _MAX_QUEUE_ENTRIES_PER_LOOKUP:
                break
    if examined:
        _sync_directory(retry_next)
        _sync_directory(retry)


def enqueue(request: dict[str, Any]) -> subprocess.Popen[bytes] | None:
    if observability.fcntl is None:
        raise RuntimeError("observability collection requires file-lock support")
    root = observability.store_root()
    observability._private_directory(root)
    pending = root / "pending"
    observability._private_directory(pending)
    queue_fd = _lock_file(root, "queue.lock")
    worker_fd = -1
    try:
        observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_EX)
        content = observability._encoded(request)
        path = pending / f"{observability._digest(content)}.json"
        observability._atomic_file(path, content, replace=False)
        worker_fd = _lock_file(root, "worker.lock")
        try:
            observability.fcntl.flock(
                worker_fd, observability.fcntl.LOCK_EX | observability.fcntl.LOCK_NB
            )
        except BlockingIOError:
            return None
        log_path = root / "worker.log"
        log_fd = os.open(
            log_path, os.O_CREAT | os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW, 0o600
        )
        try:
            observability._private_file(log_path)
            return subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "eng_lifecycle.observability_worker",
                    "drain",
                    "--worker-fd",
                    str(worker_fd),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=log_fd,
                pass_fds=(worker_fd,),
                start_new_session=True,
                close_fds=True,
            )
        finally:
            os.close(log_fd)
    finally:
        if worker_fd >= 0:
            os.close(worker_fd)
        observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_UN)
        os.close(queue_fd)


def _check_scan_authorization(repo: Path) -> None:
    if os.environ.get("ENG_OBSERVABILITY_SCAN_LOCAL_SESSIONS") != "1":
        raise RuntimeError("local session scanning is no longer authorized by the user")
    settings = load_config(repo).raw.get("observability")
    if (
        not isinstance(settings, dict)
        or settings.get("enabled") is not True
        or settings.get("scan_local_sessions") is not True
    ):
        raise RuntimeError(
            "local session scanning is no longer authorized by the repository"
        )


def _scan_local_sessions(root: Path, repo: Path) -> list[str]:
    if observability.fcntl is None:
        raise RuntimeError("observability collection requires file-lock support")
    copilot = Path.home() / ".copilot"
    session_root = copilot / "session-state"
    observability._session_directory(copilot)
    observability._session_directory(session_root)
    records = root / "records"
    cursors = root / "cursors"
    observability._private_directory(records)
    observability._private_directory(cursors)
    warnings = []
    collector_fd = _lock_file(root, "collector.lock")
    try:
        _check_scan_authorization(repo)
        observability.fcntl.flock(collector_fd, observability.fcntl.LOCK_EX)
        try:
            deadline = time.monotonic() + _SESSION_SLICE_SECONDS
            selected, incomplete = observability._next_local_session(
                cursors,
                min(deadline, time.monotonic() + _SESSION_DISCOVERY_SECONDS),
            )
            if incomplete:
                warnings.append(
                    "local session directory scan hit its bound; "
                    "historical coverage is incomplete"
                )
            if selected is None:
                return warnings
            complete, _, gaps = observability._session_records(
                selected, records, cursors, deadline
            )
        finally:
            observability.fcntl.flock(collector_fd, observability.fcntl.LOCK_UN)
        _check_scan_authorization(repo)
        if gaps:
            warnings.append("one or more session source gaps were preserved")
        if not complete:
            warnings.append("one local session remains incomplete and will resume")
    except (OSError, ValueError, TypeError, UnicodeError) as error:
        warnings.append(f"local session unavailable: {type(error).__name__}")
    finally:
        os.close(collector_fd)
    return warnings


def _process(request: dict[str, Any], root: Path) -> list[str]:
    required = ("repository", "git_directory", "execution_id", "boundary")
    if any(not isinstance(request.get(key), str) for key in required):
        raise TypeError("invalid observability work request")
    feature = request.get("feature")
    session_id = request.get("session_id")
    scan = request.get("scan_local_sessions")
    if feature is not None and not isinstance(feature, str):
        raise TypeError("invalid observability feature")
    if session_id is not None and not isinstance(session_id, str):
        raise TypeError("invalid observability session identity")
    if type(scan) is not bool:
        raise TypeError("invalid local session scan setting")
    repo = Path(request["repository"])
    hook = request.get("hook")
    if hook is not None:
        if os.environ.get("ENG_OBSERVABILITY_SESSION_HOOK") != "1":
            raise RuntimeError("session hook collection is no longer authorized")
        settings = load_config(repo).raw.get("observability")
        if not isinstance(settings, dict) or settings.get("enabled") is not True:
            raise RuntimeError("session hook collection is no longer authorized")
        if (
            not isinstance(hook, dict)
            or set(hook) != {"event", "timestamp", "detail"}
            or hook.get("event") not in ("SessionStart", "SessionEnd")
            or not valid_timestamp(hook.get("timestamp"))
            or hook.get("detail")
            not in (
                "startup",
                "resume",
                "new",
                "complete",
                "error",
                "abort",
                "timeout",
                "user_exit",
            )
            or not session_id
            or not observability._UUID.fullmatch(session_id)
        ):
            raise ValueError("invalid session hook work request")
    if scan:
        _check_scan_authorization(repo)
    if session_id:
        os.environ["ENG_OBSERVABILITY_SESSION_ID"] = session_id
    else:
        os.environ.pop("ENG_OBSERVABILITY_SESSION_ID", None)
    warnings = observability.collect(
        repo,
        Path(request["git_directory"]),
        feature,
        request["execution_id"],
        request["boundary"],
        seconds=_COLLECTION_SECONDS,
        scan_local_sessions=scan,
    )
    if any("lifecycle collection incomplete" in item for item in warnings):
        raise RuntimeError("lifecycle collection remains incomplete")
    if any("another collector is active" in item for item in warnings):
        raise RuntimeError("another collector is active")
    if any("lifecycle source unavailable" in item for item in warnings):
        raise RuntimeError("lifecycle source unavailable")
    if request.get("session_identity_invalid") is True:
        raise RuntimeError("invalid session identity")
    if session_id and any("session source unavailable" in item for item in warnings):
        raise RuntimeError("session source unavailable")
    if not scan and any("session collection is partial" in item for item in warnings):
        raise RuntimeError("session collection remains incomplete")
    if hook is not None:
        observability._write_record(
            root / "records",
            {
                "schema": 1,
                "source": "copilot-session-hook-v1",
                "source_id": f"{session_id}:{hook['event']}:{hook['timestamp']}",
                "source_session_id": session_id,
                "repository_id": observability._digest(str(repo.resolve()).encode()),
                "timestamp": hook["timestamp"],
                "kind": hook["event"],
                "fields": {
                    "detail": hook["detail"],
                    "association": "hook-reported-unverified",
                },
            },
        )
    if scan and session_id:
        scan_warnings = _scan_local_sessions(root, repo)
        if any(
            "unavailable" in item or "incomplete event" in item
            for item in scan_warnings
        ):
            raise RuntimeError("local session scan incomplete")
        warnings.extend(scan_warnings)
    return warnings


def drain(worker_fd: int) -> None:
    if observability.fcntl is None:
        raise RuntimeError("observability collection requires file-lock support")
    root = observability.store_root()
    pending = root / "pending"
    records = root / "records"
    retry = root / "retry"
    retry_next = root / "retry-next"
    observability._private_directory(records)
    observability._private_directory(pending)
    observability._private_directory(retry)
    observability._private_directory(retry_next)
    queue_fd = _lock_file(root, "queue.lock")
    attempted: set[str] = set()
    try:
        observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_EX)
        try:
            _rotate_retry_queue(retry, retry_next)
        finally:
            observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_UN)
        for _ in range(_MAX_REQUESTS_PER_DRAIN):
            observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_EX)
            turn_path = root / "queue-turn.json"
            turn = observability._read_cursor(turn_path).get("next", "pending")
            if turn not in ("pending", "retry"):
                raise ValueError("invalid observability queue turn")
            directories = (pending, retry) if turn == "pending" else (retry, pending)
            path = None
            examined = 0
            selected_directory = pending
            for directory in directories:
                with os.scandir(directory) as entries:
                    for entry in entries:
                        examined += 1
                        if entry.name.endswith(".json") and entry.name not in attempted:
                            path = Path(entry.path)
                            selected_directory = directory
                            break
                        if examined >= _MAX_QUEUE_ENTRIES_PER_LOOKUP:
                            break
                if path is not None or examined >= _MAX_QUEUE_ENTRIES_PER_LOOKUP:
                    break
            if path is None:
                observability.fcntl.flock(worker_fd, observability.fcntl.LOCK_UN)
                observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_UN)
                break
            attempted.add(path.name)
            next_turn = "retry" if selected_directory == pending else "pending"
            observability._atomic_file(
                turn_path,
                observability._encoded({"schema": 1, "next": next_turn}),
                replace=True,
            )
            observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_UN)
            try:
                request = observability._read_cursor(path)
                warnings = _process(request, root)
                observability._write_record(
                    records,
                    {
                        "schema": 1,
                        "source": "observability-worker-v1",
                        "source_id": path.stem,
                        "kind": "worker-result",
                        "fields": {"warnings": sorted(set(warnings))},
                    },
                )
                observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_EX)
                observability._private_file(path)
                path.unlink()
                _sync_directory(selected_directory)
                observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_UN)
            except (
                OSError,
                ValueError,
                TypeError,
                RuntimeError,
                UnicodeError,
            ) as error:
                observability._write_record(
                    records,
                    {
                        "schema": 1,
                        "source": "observability-worker-failure-v1",
                        "source_id": f"{path.stem}:{uuid4().hex}",
                        "kind": "worker-failure",
                        "fields": {
                            "error_type": type(error).__name__,
                            "reason": str(error)
                            if isinstance(error, RuntimeError)
                            else None,
                            "occurred_at": datetime.now(UTC).isoformat(),
                        },
                    },
                )
                observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_EX)
                os.replace(path, retry_next / path.name)
                _sync_directory(selected_directory)
                _sync_directory(retry_next)
                observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_UN)
    finally:
        os.close(queue_fd)
        os.close(worker_fd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("enqueue", "drain"))
    parser.add_argument("--repo")
    parser.add_argument("--git-directory")
    parser.add_argument("--feature")
    parser.add_argument("--execution-id")
    parser.add_argument("--boundary", choices=("before", "after"))
    parser.add_argument("--scan-local-sessions", action="store_true")
    parser.add_argument("--worker-fd", type=int)
    args = parser.parse_args()
    if args.action == "drain":
        if args.worker_fd is None:
            parser.error("drain requires --worker-fd")
        sys.excepthook = lambda error_type, _error, _traceback: print(
            f"observability worker crashed: {error_type.__name__}", file=sys.stderr
        )
        drain(args.worker_fd)
        return 0
    if not all((args.repo, args.git_directory, args.execution_id, args.boundary)):
        parser.error(
            "enqueue requires repository, git directory, execution ID, and boundary"
        )
    session_id = os.environ.get("ENG_OBSERVABILITY_SESSION_ID")
    session_identity_invalid = bool(
        session_id and not observability._UUID.fullmatch(session_id)
    )
    try:
        enqueue(
            {
                "schema": 1,
                "repository": args.repo,
                "git_directory": args.git_directory,
                "feature": args.feature,
                "execution_id": args.execution_id,
                "boundary": args.boundary,
                "session_id": None if session_identity_invalid else session_id,
                "session_identity_invalid": session_identity_invalid,
                "scan_local_sessions": args.scan_local_sessions,
            }
        )
    except (OSError, ValueError, TypeError, RuntimeError, UnicodeError) as error:
        print(
            f"observability enqueue failed: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
