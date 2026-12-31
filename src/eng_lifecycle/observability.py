from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:
    fcntl = None

from .copilot_evidence import normalize_copilot_event
from .evidence import feature_storage_dir

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_VALUE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_. /:+-]{0,255}$")
_TASK = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[0-9]+$")
_SESSION_CHUNK_SIZE = 256 * 1024
_LIFECYCLE_FIELDS = (
    "schema",
    "event_id",
    "execution_id",
    "integration_id",
    "command",
    "feature",
    "branch",
    "event_type",
    "started_at",
    "ended_at",
    "occurred_at",
    "timestamp",
    "duration_seconds",
    "outcome",
    "exit_code",
    "candidate_commit",
    "candidate_tree",
    "checkpoint_id",
    "decision",
    "reviewed_at",
    "approved_at",
    "passed",
    "failed_count",
    "pr_number",
)


def _encoded(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def store_root() -> Path:
    state = os.environ.get("XDG_STATE_HOME")
    base = Path(state) if state else Path.home() / ".local" / "state"
    if not base.is_absolute():
        raise ValueError("XDG_STATE_HOME must be absolute")
    return base / "eng-lifecycle" / "observability"


def _private_directory(path: Path) -> None:
    for component in reversed((path, *path.parents)):
        try:
            info = component.lstat()
        except FileNotFoundError:
            component.mkdir(mode=0o700)
            info = component.lstat()
        if not stat.S_ISDIR(info.st_mode):
            raise PermissionError(
                "observability path contains a non-directory or symbolic link"
            )
        if info.st_uid not in (0, os.getuid()):
            raise PermissionError("observability path has an untrusted owner")
        if info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX:
            raise PermissionError(
                "observability path has a writable untrusted ancestor"
            )
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise PermissionError(
            "observability directory is not private and owner-controlled"
        )


def _private_file(path: Path) -> None:
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise PermissionError("observability file is not private and owner-controlled")


def _atomic_file(path: Path, content: bytes, *, replace: bool) -> None:
    descriptor, temporary = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temporary, path)
        else:
            try:
                os.link(temporary, path, follow_symlinks=False)
            except FileExistsError:
                _private_file(path)
                if path.read_bytes() != content:
                    raise ValueError(
                        "existing observability record does not match its identity"
                    )
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _write_record(directory: Path, record: dict[str, Any]) -> None:
    path = directory / f"{_digest(_encoded(record))}.json"
    if path.exists():
        _private_file(path)
        with path.open(encoding="utf-8") as file:
            existing = json.load(file)
        if (
            not isinstance(existing, dict)
            or {key: value for key, value in existing.items() if key != "collected_at"}
            != record
        ):
            raise ValueError(
                "existing observability record does not match its identity"
            )
        return
    content = _encoded({**record, "collected_at": datetime.now(UTC).isoformat()})
    _atomic_file(path, content, replace=False)


def _scalar(value: object) -> bool:
    return (
        value is None
        or type(value) in (int, float, bool)
        or (isinstance(value, str) and _VALUE.fullmatch(value) is not None)
    )


def _lifecycle_record(
    path: Path, git_directory: Path, repository_id: str
) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("lifecycle source is not a regular file")
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict) or value.get("schema") != 1:
        raise ValueError("unsupported lifecycle evidence record")
    fields = {
        key: value[key]
        for key in _LIFECYCLE_FIELDS
        if key in value and _scalar(value[key])
    }
    state = value.get("recorded_git_state")
    if isinstance(state, dict) and _scalar(state.get("head")):
        fields["head"] = state.get("head")
    details = value.get("details")
    if isinstance(details, dict):
        fields["details"] = {
            key: details[key]
            for key in (
                "previous_execution_id",
                "previous_phase",
                "completion_event_missing",
            )
            if key in details and _scalar(details[key])
        }
    for key in ("commands", "commit_gate"):
        checks = value.get(key)
        if isinstance(checks, list):
            fields[key] = [
                {
                    name: check[name]
                    for name in (
                        "started_at",
                        "ended_at",
                        "duration_seconds",
                        "exit_code",
                    )
                    if name in check and _scalar(check[name])
                }
                for check in checks
                if isinstance(check, dict)
            ]
    dispositions = value.get("path_dispositions")
    if isinstance(dispositions, list):
        fields["work_items"] = sorted(
            {
                item["task"]
                for item in dispositions
                if isinstance(item, dict)
                and isinstance(item.get("task"), str)
                and _TASK.fullmatch(item["task"])
            }
        )
    relative_path = path.relative_to(git_directory)
    relative = str(relative_path)
    return {
        "schema": 1,
        "source": "lifecycle-json-v1",
        "source_id": _digest(relative.encode()),
        "source_version": value["schema"],
        "repository_id": repository_id,
        "kind": "integration-events"
        if "integration-events" in relative_path.parts
        else path.parent.name
        if path.name
        not in (
            "commit.json",
            "evidence.json",
            "architecture-review.json",
            "approval.json",
            "integration-state.json",
            "integration-evidence.json",
        )
        else path.stem,
        "fields": fields,
    }


def _lifecycle_paths(git_directory: Path, feature: str | None) -> list[Path]:
    paths: list[Path] = []
    for name in ("engineering-lifecycle-events", "engineering-lifecycle-running"):
        directory = git_directory / name
        if directory.is_dir():
            paths.extend(directory.glob("*.json"))
    if feature:
        directory = feature_storage_dir(git_directory, feature)
        for name in (
            "commit.json",
            "evidence.json",
            "architecture-review.json",
            "approval.json",
            "integration-state.json",
            "integration-evidence.json",
        ):
            path = directory / name
            if path.exists():
                paths.append(path)
        for name in ("checkpoints", "focused-verification", "integration-events"):
            child = directory / name
            if child.is_dir():
                paths.extend(child.rglob("*.json"))
    return sorted(paths, key=lambda path: path.stat().st_mtime_ns, reverse=True)


def _read_cursor(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    _private_file(path)
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise TypeError("invalid session collection cursor")
    return value


def _session_directory(path: Path) -> None:
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o022
    ):
        raise PermissionError("session source directory is not owner-controlled")


def _next_local_session(cursors: Path) -> str | None:
    copilot = Path.home() / ".copilot"
    session_root = copilot / "session-state"
    _session_directory(copilot)
    _session_directory(session_root)
    cursor_path = cursors / "local-session-discovery.json"
    cursor = _read_cursor(cursor_path)
    last = cursor.get("last", "")
    if not isinstance(last, str):
        raise TypeError("invalid local session discovery cursor")
    candidates = sorted(
        entry.name for entry in session_root.iterdir() if _UUID.fullmatch(entry.name)
    )
    if not candidates:
        return None
    selected = next((name for name in candidates if name > last), candidates[0])
    _atomic_file(cursor_path, _encoded({"schema": 1, "last": selected}), replace=True)
    return selected


def _extend_session_hash(
    hasher: Any, chunks: list[str], tail_length: int, data: bytes
) -> tuple[Any, int]:
    remaining = memoryview(data)
    while remaining:
        size = min(_SESSION_CHUNK_SIZE - tail_length, len(remaining))
        hasher.update(remaining[:size])
        tail_length += size
        remaining = remaining[size:]
        if tail_length == _SESSION_CHUNK_SIZE:
            chunks.append(hasher.hexdigest())
            tail_length = 0
            hasher = hashlib.sha256()
    return hasher, tail_length


def _session_gap(
    records: Path, session_id: str, position: int, length: int, digest: str, reason: str
) -> None:
    _write_record(
        records,
        {
            "schema": 1,
            "source": "copilot-session-gap-v1",
            "source_id": f"{session_id}:{position}:{digest}",
            "source_session_id": session_id,
            "kind": "source-gap",
            "fields": {"offset": position, "length": length, "error_type": reason},
        },
    )


def _session_records(
    session_id: str, records: Path, cursors: Path, deadline: float
) -> tuple[bool, int, int]:
    if not _UUID.fullmatch(session_id):
        raise ValueError("session identity is not a canonical UUID")
    copilot = Path.home() / ".copilot"
    session_root = copilot / "session-state"
    session_directory = session_root / session_id
    for directory in (copilot, session_root, session_directory):
        _session_directory(directory)
    source = session_directory / "events.jsonl"
    if source.is_symlink():
        raise ValueError("session source must not be a symbolic link")
    descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
    count = 0
    gaps = 0
    with os.fdopen(descriptor, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise PermissionError(
                "session source is not an owner-controlled regular file"
            )
        prefix = _digest(file.read(128))
        cursor_path = cursors / f"{session_id}.json"
        cursor = _read_cursor(cursor_path)
        offset = cursor.get("offset", 0)
        if (
            cursor.get("device") != info.st_dev
            or cursor.get("inode") != info.st_ino
            or cursor.get("prefix") != prefix
            or cursor.get("adapter_revision") != 3
            or type(offset) is not int
            or offset < 0
            or offset > info.st_size
        ):
            offset = 0
        chunks = cursor.get("chunk_hashes", [])
        verification_index = cursor.get("verification_index", 0)
        if (
            not isinstance(chunks, list)
            or any(not isinstance(item, str) or len(item) != 64 for item in chunks)
            or len(chunks) != offset // _SESSION_CHUNK_SIZE
            or type(verification_index) is not int
            or verification_index < 0
        ):
            offset = 0
            chunks = []
            verification_index = 0
        if chunks:
            verification_index %= len(chunks)
            file.seek(verification_index * _SESSION_CHUNK_SIZE)
            chunk = file.read(_SESSION_CHUNK_SIZE)
            if len(chunk) != _SESSION_CHUNK_SIZE:
                raise OSError("session source changed while validating cursor")
            if _digest(chunk) != chunks[verification_index]:
                offset = 0
                chunks = []
                verification_index = 0
            else:
                verification_index = (verification_index + 1) % len(chunks)
        tail_length = offset % _SESSION_CHUNK_SIZE
        file.seek(offset - tail_length)
        tail = file.read(tail_length)
        if len(tail) != tail_length:
            raise OSError("session source changed while validating cursor")
        hasher = hashlib.sha256(tail)
        if offset and cursor.get("tail_digest") != hasher.hexdigest():
            offset = 0
            chunks = []
            verification_index = 0
            tail_length = 0
            hasher = hashlib.sha256()
        file.seek(offset)
        while time.monotonic() < deadline and offset < info.st_size:
            position = file.tell()
            line = file.readline(4 * 1024 * 1024 + 1)
            if not line:
                break
            if len(line) > 4 * 1024 * 1024:
                gap_hasher = hashlib.sha256()
                next_hasher = hasher.copy()
                next_chunks = chunks.copy()
                next_tail_length = tail_length
                gap_length = 0
                while True:
                    gap_hasher.update(line)
                    gap_length += len(line)
                    next_hasher, next_tail_length = _extend_session_hash(
                        next_hasher, next_chunks, next_tail_length, line
                    )
                    if line.endswith(b"\n"):
                        break
                    if time.monotonic() >= deadline:
                        file.seek(position)
                        break
                    line = file.readline(_SESSION_CHUNK_SIZE)
                    if not line:
                        file.seek(position)
                        break
                if not line or not line.endswith(b"\n"):
                    break
                _session_gap(
                    records,
                    session_id,
                    position,
                    gap_length,
                    gap_hasher.hexdigest(),
                    "oversized",
                )
                hasher, chunks, tail_length = next_hasher, next_chunks, next_tail_length
                offset = file.tell()
                gaps += 1
                continue
            if not line.endswith(b"\n"):
                file.seek(position)
                break
            try:
                event = json.loads(line)
                observation = normalize_copilot_event(event, session_id)
            except (ValueError, TypeError, UnicodeError) as error:
                _session_gap(
                    records,
                    session_id,
                    position,
                    len(line),
                    _digest(line),
                    type(error).__name__,
                )
                gaps += 1
                observation = None
            if observation is not None:
                _write_record(
                    records,
                    {
                        "schema": 1,
                        "source": "copilot-session-jsonl-best-effort-v1",
                        "normalization_version": 2,
                        **observation,
                    },
                )
                count += 1
            hasher, tail_length = _extend_session_hash(
                hasher, chunks, tail_length, line
            )
            offset = file.tell()
        cursor = {
            "schema": 1,
            "adapter_revision": 3,
            "device": info.st_dev,
            "inode": info.st_ino,
            "prefix": prefix,
            "chunk_hashes": chunks,
            "tail_digest": hasher.hexdigest(),
            "verification_index": verification_index,
            "offset": offset,
        }
        _atomic_file(cursor_path, _encoded(cursor), replace=True)
        return offset >= info.st_size, count, gaps


def collect(
    repo: Path,
    git_directory: Path,
    feature: str | None,
    execution_id: str,
    boundary: str,
    seconds: float = 0.25,
    scan_local_sessions: bool = False,
) -> list[str]:
    root = store_root()
    _private_directory(root)
    records = root / "records"
    cursors = root / "cursors"
    _private_directory(records)
    _private_directory(cursors)
    if fcntl is None:
        raise RuntimeError("observability collection requires file-lock support")
    lock_path = root / "collector.lock"
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "r+") as lock:
        _private_file(lock_path)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return ["another collector is active; this collection is incomplete"]
        started = time.monotonic()
        deadline = started + seconds
        warnings: list[str] = []
        repository_id = _digest(str(repo.resolve()).encode())
        session_id = os.environ.get("ENG_OBSERVABILITY_SESSION_ID")
        selected_session = session_id
        if scan_local_sessions:
            try:
                selected_session = _next_local_session(cursors)
            except (OSError, ValueError, TypeError, UnicodeError) as error:
                warnings.append(
                    f"local session discovery unavailable: {type(error).__name__}"
                )
                selected_session = None
        if not selected_session:
            warnings.append(
                "session source unavailable: "
                + (
                    "no local session selected"
                    if scan_local_sessions
                    else "no explicit session identity"
                )
            )
        else:
            try:
                complete, _, gaps = _session_records(
                    selected_session, records, cursors, started + seconds / 2
                )
                if not complete:
                    warnings.append("session collection is partial and will resume")
                if gaps:
                    warnings.append(f"session collection recorded {gaps} source gaps")
            except (
                OSError,
                ValueError,
                TypeError,
                UnicodeError,
                json.JSONDecodeError,
            ) as error:
                warnings.append(f"session source unavailable: {type(error).__name__}")
        paths = _lifecycle_paths(git_directory, feature)
        priority = paths[:10]
        history = sorted(
            (
                (_digest(str(path.relative_to(git_directory)).encode()), path)
                for path in paths
            ),
            key=lambda item: item[0],
        )
        history_cursor_path = cursors / f"lifecycle-{repository_id}.json"
        history_cursor = _read_cursor(history_cursor_path)
        last = history_cursor.get("last", "")
        if not isinstance(last, str):
            raise TypeError("invalid lifecycle collection cursor")
        pending = [(key, path) for key, path in history if key > last]
        pending_paths = [(None, path) for path in priority] + pending
        incomplete = False
        skipped_priority = False
        for index, (key, path) in enumerate(pending_paths):
            if time.monotonic() >= deadline:
                warnings.append(
                    f"lifecycle collection incomplete ({index}/{len(pending_paths)} sources)"
                )
                incomplete = True
                break
            if key is None and time.monotonic() >= started + seconds * 0.75:
                skipped_priority = True
                continue
            try:
                _write_record(
                    records, _lifecycle_record(path, git_directory, repository_id)
                )
            except (OSError, ValueError, UnicodeError, json.JSONDecodeError) as error:
                warnings.append(f"lifecycle source unavailable: {type(error).__name__}")
            if key is not None:
                last = key
        if not incomplete:
            last = ""
        if skipped_priority:
            warnings.append("recent lifecycle collection incomplete")
        _atomic_file(
            history_cursor_path, _encoded({"schema": 1, "last": last}), replace=True
        )
        _write_record(
            records,
            {
                "schema": 1,
                "source": "lifecycle-collection-v1",
                "source_id": f"{execution_id}:{boundary}",
                "repository_id": repository_id,
                "kind": "collection",
                "fields": {
                    "execution_id": execution_id,
                    "boundary": boundary,
                    "feature": feature,
                    "session_id": session_id
                    if not scan_local_sessions
                    and session_id
                    and _UUID.fullmatch(session_id)
                    else None,
                    "session_association": (
                        "explicit-environment"
                        if not scan_local_sessions
                        and session_id
                        and _UUID.fullmatch(session_id)
                        else "unavailable"
                    ),
                    "warnings": warnings,
                },
            },
        )
        return warnings


def summary() -> dict[str, Any]:
    root = store_root()
    _private_directory(root)
    records = root / "records"
    _private_directory(records)
    records_by_event: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(
        list
    )
    for path in records.glob("*.json"):
        _private_file(path)
        with path.open(encoding="utf-8") as file:
            record = json.load(file)
        if not isinstance(record, dict) or record.get("schema") != 1:
            raise ValueError("invalid observability record")
        identity = record.get("source_event_id") or record.get("source_id")
        source = record.get("source")
        if not isinstance(identity, str) or not isinstance(source, str):
            raise TypeError("observability record is missing source identity")
        event_scope = record.get("source_session_id")
        event_id = record.get("source_event_id")
        if isinstance(event_scope, str) and isinstance(event_id, str):
            event_key = (source, event_scope, event_id)
        else:
            scope = record.get("repository_id") or ""
            if not isinstance(scope, str):
                raise TypeError("observability record has an invalid source scope")
            event_key = (source, scope, identity)
        records_by_event[event_key].append(record)
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for event_records in records_by_event.values():
        versions = [item.get("normalization_version", 1) for item in event_records]
        if any(type(version) is not int or version < 1 for version in versions):
            raise ValueError("invalid observability normalization version")
        latest_version = max(versions)
        for record in event_records:
            if record.get("normalization_version", 1) != latest_version:
                continue
            identity = record.get("source_event_id") or record.get("source_id")
            source = record["source"]
            fields = record.get("fields")
            scope = record.get("repository_id") or record.get("source_session_id") or ""
            if record.get("kind") == "session.usage_record":
                accounting = (
                    fields.get("accounting") if isinstance(fields, dict) else None
                )
                usage_id = (
                    accounting.get("usageId") if isinstance(accounting, dict) else None
                )
                source_session = (
                    accounting.get("sourceSessionId")
                    if isinstance(accounting, dict)
                    else None
                )
                if isinstance(usage_id, str) and usage_id:
                    identity = usage_id
                    if isinstance(source_session, str) and source_session:
                        scope = source_session
            if not isinstance(scope, str) or not isinstance(identity, str):
                raise TypeError("observability record has an invalid source scope")
            groups[(source, scope, identity)].append(record)
    kinds: Counter[str] = Counter()
    models: Counter[str] = Counter()
    token_totals: Counter[str] = Counter()
    ambiguous = 0
    missing_usage_ids = 0
    latest_collection: dict[str, Any] | None = None
    latest_worker_result: dict[str, Any] | None = None
    for observations in groups.values():
        field_versions = {_encoded(item.get("fields")) for item in observations}
        if len(field_versions) != 1:
            ambiguous += 1
            continue
        record = observations[0]
        kinds[str(record.get("kind", "unknown"))] += 1
        fields = record.get("fields")
        if record.get("kind") == "collection" and (
            latest_collection is None
            or str(record.get("collected_at", ""))
            > str(latest_collection.get("collected_at", ""))
        ):
            latest_collection = record
        if record.get("kind") in ("worker-result", "worker-failure") and (
            latest_worker_result is None
            or str(record.get("collected_at", ""))
            > str(latest_worker_result.get("collected_at", ""))
        ):
            latest_worker_result = record
        if record.get("kind") == "session.usage_record" and isinstance(fields, dict):
            accounting = fields.get("accounting")
            if not isinstance(accounting, dict) or not accounting.get("usageId"):
                missing_usage_ids += 1
                continue
            if isinstance(fields.get("model"), str):
                models[fields["model"]] += 1
            for name in (
                "inputTokens",
                "outputTokens",
                "cacheReadTokens",
                "cacheWriteTokens",
            ):
                value = fields.get(name)
                if type(value) is int and value >= 0:
                    token_totals[name] += value
    pending = root / "pending"
    pending_count = 0
    if pending.exists():
        _private_directory(pending)
        for path in pending.glob("*.json"):
            _private_file(path)
            pending_count += 1
    worker_log = root / "worker.log"
    worker_log_bytes = 0
    if worker_log.exists():
        _private_file(worker_log)
        worker_log_bytes = worker_log.stat().st_size
    return {
        "schema": 1,
        "source_identities": len(groups),
        "ambiguous_revisions": ambiguous,
        "kinds": dict(kinds),
        "usage_records_by_model": dict(models),
        "reported_token_totals": dict(token_totals),
        "usage_records_without_ids": missing_usage_ids,
        "latest_collection": latest_collection,
        "latest_worker_result": latest_worker_result,
        "pending_requests": pending_count,
        "worker_log_bytes": worker_log_bytes,
        "coverage": "partial or unknown; consult collector warnings and source cursors",
        "note": "Counters can overlap; reported usage is not verified billing.",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--git-directory", required=True)
    parser.add_argument("--feature")
    parser.add_argument("--execution-id", required=True)
    parser.add_argument("--boundary", choices=("before", "after"), required=True)
    parser.add_argument("--scan-local-sessions", action="store_true")
    args = parser.parse_args()
    try:
        warnings = collect(
            Path(args.repo),
            Path(args.git_directory),
            args.feature,
            args.execution_id,
            args.boundary,
            scan_local_sessions=args.scan_local_sessions,
        )
    except (
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
        UnicodeError,
        json.JSONDecodeError,
    ) as error:
        print(
            f"observability collection failed: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    for warning in warnings:
        print(f"observability: {warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
