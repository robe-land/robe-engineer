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


def _scan_local_sessions(root: Path) -> list[str]:
    if observability.fcntl is None:
        raise RuntimeError("observability collection requires file-lock support")
    copilot = Path.home() / ".copilot"
    session_root = copilot / "session-state"
    observability._session_directory(copilot)
    observability._session_directory(session_root)
    records = root / "records"
    cursors = root / "cursors"
    warnings = []
    collector_fd = _lock_file(root, "collector.lock")
    try:
        observability.fcntl.flock(collector_fd, observability.fcntl.LOCK_EX)
        for path in session_root.iterdir():
            if not observability._UUID.fullmatch(path.name):
                continue
            try:
                source = path / "events.jsonl"
                if not source.exists():
                    continue
                target_size = source.stat().st_size
                previous_offset = None
                while True:
                    complete, _, gaps = observability._session_records(
                        path.name, records, cursors, time.monotonic() + 30
                    )
                    if gaps:
                        warnings.append(
                            "one or more session source gaps were preserved"
                        )
                    cursor = observability._read_cursor(cursors / f"{path.name}.json")
                    offset = cursor.get("offset")
                    if complete or type(offset) is int and offset >= target_size:
                        break
                    if type(offset) is not int:
                        raise ValueError("invalid session collection offset")
                    if offset == previous_offset:
                        warnings.append("one or more sessions have an incomplete event")
                        break
                    previous_offset = offset
            except (OSError, ValueError, TypeError, UnicodeError) as error:
                warnings.append(f"local session unavailable: {type(error).__name__}")
    finally:
        os.close(collector_fd)
    return warnings


def _process(
    request: dict[str, Any], root: Path, *, scan_all: bool = True
) -> list[str]:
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
    if session_id:
        os.environ["ENG_OBSERVABILITY_SESSION_ID"] = session_id
    else:
        os.environ.pop("ENG_OBSERVABILITY_SESSION_ID", None)
    warnings = observability.collect(
        Path(request["repository"]),
        Path(request["git_directory"]),
        feature,
        request["execution_id"],
        request["boundary"],
        seconds=float("inf"),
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
    if scan and scan_all:
        scan_warnings = _scan_local_sessions(root)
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
    observability._private_directory(records)
    seen: set[str] = set()
    scanned: set[str] = set()
    queue_fd = _lock_file(root, "queue.lock")
    try:
        while True:
            observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_EX)
            paths = sorted(
                path for path in pending.glob("*.json") if path.name not in seen
            )
            if not paths:
                observability.fcntl.flock(worker_fd, observability.fcntl.LOCK_UN)
                observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_UN)
                break
            path = paths[0]
            scan_batch = {item.name for item in paths}
            observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_UN)
            try:
                request = observability._read_cursor(path)
                scan_all = path.name not in scanned
                warnings = _process(request, root, scan_all=scan_all)
                if request.get("scan_local_sessions") is True and scan_all:
                    scanned.update(scan_batch)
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
                _sync_directory(pending)
                observability.fcntl.flock(queue_fd, observability.fcntl.LOCK_UN)
            except (
                OSError,
                ValueError,
                TypeError,
                RuntimeError,
                UnicodeError,
            ) as error:
                seen.add(path.name)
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
