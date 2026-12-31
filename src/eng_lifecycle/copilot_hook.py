from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from . import observability, observability_worker
from .config import LifecycleError, load_config
from .evidence import valid_timestamp
from .gitops import GitError, git_dir, repository_root


def enqueue_hook(payload: object) -> subprocess.Popen[bytes] | None:
    if os.environ.get("ENG_OBSERVABILITY_SESSION_HOOK") != "1":
        return
    if not isinstance(payload, dict):
        raise TypeError("invalid Copilot hook payload")
    event = payload.get("hook_event_name")
    session_id = payload.get("session_id")
    timestamp = payload.get("timestamp")
    cwd = payload.get("cwd")
    if (
        event not in ("SessionStart", "SessionEnd")
        or not isinstance(session_id, str)
        or not observability._UUID.fullmatch(session_id)
        or not valid_timestamp(timestamp)
        or not isinstance(cwd, str)
        or not Path(cwd).is_absolute()
    ):
        raise ValueError("invalid Copilot session hook metadata")
    detail = payload.get("source" if event == "SessionStart" else "reason")
    allowed = (
        ("startup", "resume", "new")
        if event == "SessionStart"
        else ("complete", "error", "abort", "timeout", "user_exit")
    )
    if detail not in allowed:
        raise ValueError("invalid Copilot session hook detail")
    repo = repository_root(Path(cwd))
    if not (repo / ".github" / "lifecycle.json").is_file():
        return
    settings = load_config(repo).raw.get("observability")
    if not isinstance(settings, dict) or settings.get("enabled") is not True:
        return
    return observability_worker.enqueue(
        {
            "schema": 1,
            "repository": str(repo),
            "git_directory": str(git_dir(repo)),
            "execution_id": uuid4().hex,
            "boundary": "before" if event == "SessionStart" else "after",
            "feature": None,
            "session_id": session_id,
            "session_identity_invalid": False,
            "scan_local_sessions": False,
            "hook": {"event": event, "timestamp": timestamp, "detail": detail},
        }
    )


def main() -> int:
    if os.environ.get("ENG_OBSERVABILITY_SESSION_HOOK") != "1":
        return 0
    try:
        data = sys.stdin.buffer.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ValueError("Copilot hook payload exceeds the size limit")
        enqueue_hook(json.loads(data))
    except (
        GitError,
        LifecycleError,
        OSError,
        UnicodeError,
        ValueError,
        TypeError,
        RuntimeError,
    ) as error:
        print(f"observability hook failed: {type(error).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
