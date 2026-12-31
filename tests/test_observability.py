from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from eng_lifecycle.cli import collect_observability
from eng_lifecycle.copilot_evidence import normalize_copilot_event
from eng_lifecycle.observability import collect, store_root, summary

SESSION = "12345678-1234-4234-8234-123456789abc"
STAMP = "2026-12-31T19:56:53.341Z"


def event(kind: str, identity: str, data: dict[str, object]) -> dict[str, object]:
    return {"id": identity, "type": kind, "timestamp": STAMP, "data": data}


class ObservabilityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name)
        self.repo = self.home / "repo"
        self.git = self.repo / ".git"
        (self.git / "engineering-lifecycle-events").mkdir(parents=True)
        self.session = self.home / ".copilot" / "session-state" / SESSION
        self.session.mkdir(parents=True)
        self.source = self.session / "events.jsonl"
        self.environment = patch.dict(
            os.environ,
            {
                "HOME": str(self.home),
                "XDG_STATE_HOME": str(self.home / "state"),
                "ENG_OBSERVABILITY_SESSION_ID": SESSION,
            },
        )
        self.environment.start()

    def tearDown(self) -> None:
        self.environment.stop()
        self.temporary.cleanup()

    def write_events(self, events: list[dict[str, object]]) -> None:
        self.source.write_text(
            "".join(json.dumps(item) + "\n" for item in events), encoding="utf-8"
        )

    def run_collection(self, execution_id: str = "first") -> list[str]:
        return collect(self.repo, self.git, "feature/test", execution_id, "after", 60)

    def test_adapter_allowlists_metadata_without_raw_arguments_or_outputs(self) -> None:
        item = event(
            "tool.execution_start",
            "event-1",
            {
                "toolCallId": "call-1",
                "toolName": "view",
                "arguments": {
                    "path": "/sensitive/project/docs/decisions/adr.md",
                    "secret": "must-not-be-preserved",
                },
                "result": "private source",
            },
        )
        normalized = normalize_copilot_event(item, SESSION)
        serialized = json.dumps(normalized)
        self.assertIn('"category": "decision"', serialized)
        self.assertNotIn("/sensitive", serialized)
        self.assertNotIn("must-not-be-preserved", serialized)
        self.assertNotIn("private source", serialized)
        skill = normalize_copilot_event(
            event(
                "tool.execution_start",
                "event-2",
                {
                    "toolName": "skill",
                    "arguments": {"skill": "engineering-review"},
                },
            ),
            SESSION,
        )
        self.assertEqual(skill["fields"]["skill"], "engineering-review")

    def test_partial_session_resumes_without_duplicate_usage(self) -> None:
        start = event(
            "session.start", "start", {"sessionId": SESSION, "selectedModel": "auto"}
        )
        usage = event(
            "session.usage_record",
            "usage-event",
            {
                "usage": {
                    "model": "model-a",
                    "inputTokens": 12,
                    "accounting": {"usageId": "usage-1", "sourceSessionId": SESSION},
                },
            },
        )
        self.write_events([start])
        with self.source.open("a", encoding="utf-8") as file:
            file.write(json.dumps(usage))
        warnings = self.run_collection()
        self.assertTrue(any("partial" in warning for warning in warnings))
        with self.source.open("a", encoding="utf-8") as file:
            file.write("\n")
        self.run_collection("second")
        self.run_collection("third")
        report = summary()
        self.assertEqual(report["usage_records_by_model"], {"model-a": 1})
        self.assertEqual(report["reported_token_totals"], {"inputTokens": 12})
        cursor = json.loads((store_root() / "cursors" / f"{SESSION}.json").read_text())
        self.assertEqual(cursor["offset"], self.source.stat().st_size)

    def test_repeated_usage_identity_does_not_inflate_totals(self) -> None:
        data = {
            "usage": {
                "model": "model-a",
                "inputTokens": 12,
                "accounting": {"usageId": "same", "sourceSessionId": SESSION},
            }
        }
        self.write_events(
            [
                event("session.start", "start", {"sessionId": SESSION}),
                event("session.usage_record", "one", data),
                event("session.usage_record", "two", data),
            ]
        )
        self.run_collection()
        report = summary()
        self.assertEqual(report["usage_records_by_model"], {"model-a": 1})
        self.assertEqual(report["reported_token_totals"], {"inputTokens": 12})

    def test_long_usage_id_and_adapter_upgrade_do_not_duplicate_usage(self) -> None:
        from eng_lifecycle.observability import _write_record

        data = {
            "usage": {
                "model": "model-a",
                "inputTokens": 12,
                "accounting": {"usageId": "x" * 492, "sourceSessionId": SESSION},
            }
        }
        usage = event("session.usage_record", "usage-event", data)
        self.write_events(
            [event("session.start", "start", {"sessionId": SESSION}), usage]
        )
        self.run_collection()
        normalized = normalize_copilot_event(usage, SESSION)
        self.assertNotIn("x" * 492, json.dumps(normalized))
        old_fields = {
            "model": "model-a",
            "inputTokens": 12,
            "accounting": {"sourceSessionId": SESSION},
        }
        _write_record(
            store_root() / "records",
            {
                "schema": 1,
                "source": "copilot-session-jsonl-best-effort-v1",
                **normalized,
                "fields": old_fields,
            },
        )
        report = summary()
        self.assertEqual(report["kinds"]["session.usage_record"], 1)
        self.assertEqual(report["usage_records_by_model"], {"model-a": 1})
        self.assertEqual(report["reported_token_totals"], {"inputTokens": 12})
        self.assertEqual(report["usage_records_without_ids"], 0)

    def test_rotated_source_reimports_without_losing_existing_evidence(self) -> None:
        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        self.run_collection()
        replacement = self.session / "replacement.jsonl"
        replacement.write_text(
            json.dumps(
                event(
                    "tool.execution_start",
                    "new",
                    {"toolName": "skill", "arguments": {"skill": "test-strategy"}},
                )
            )
            + "\n",
            encoding="utf-8",
        )
        os.replace(replacement, self.source)
        self.run_collection("second")
        self.assertEqual(summary()["kinds"]["session.start"], 1)
        self.assertEqual(summary()["kinds"]["tool.execution_start"], 1)

    def test_in_place_rewrite_beyond_prefix_is_reimported(self) -> None:
        start = event(
            "session.start", "start", {"sessionId": SESSION, "padding": "x" * 200}
        )
        original = event(
            "tool.execution_start", "old", {"toolName": "view", "toolCallId": "old"}
        )
        self.write_events([start, original])
        self.run_collection()
        replacement = event(
            "tool.execution_start", "new", {"toolName": "view", "toolCallId": "new"}
        )
        self.write_events([start, replacement])
        self.run_collection("second")
        self.assertEqual(summary()["kinds"]["tool.execution_start"], 2)

    def test_session_directory_symlink_is_rejected(self) -> None:
        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        target = self.session.with_name("moved")
        self.session.rename(target)
        self.session.symlink_to(target, target_is_directory=True)
        warnings = self.run_collection()
        self.assertTrue(any("PermissionError" in warning for warning in warnings))

    def test_lifecycle_backfill_progresses_alongside_session_collection(self) -> None:
        directory = self.git / "engineering-lifecycle-events"
        for index in range(40):
            (directory / f"{index:02}.json").write_text(
                json.dumps({"schema": 1, "event_id": f"event-{index}"})
            )
        from eng_lifecycle.observability import _write_record

        clock = [0.0]
        sessions = []

        def write_record(path: Path, record: dict[str, object]) -> None:
            if record["source"] == "lifecycle-json-v1":
                clock[0] += 0.08
            _write_record(path, record)

        def collect_session(*args: object) -> tuple[bool, int]:
            sessions.append(args)
            clock[0] += 0.3
            return True, 0

        with (
            patch(
                "eng_lifecycle.observability.time.monotonic",
                side_effect=lambda: clock[0],
            ),
            patch(
                "eng_lifecycle.observability._write_record", side_effect=write_record
            ),
            patch(
                "eng_lifecycle.observability._session_records",
                side_effect=collect_session,
            ),
        ):
            for index in range(15):
                collect(self.repo, self.git, None, str(index), "after", 1.0)
        records = [
            json.loads(path.read_text())
            for path in (store_root() / "records").glob("*.json")
        ]
        self.assertEqual(len(sessions), 15)
        self.assertEqual(
            len(
                {
                    item["source_id"]
                    for item in records
                    if item["source"] == "lifecycle-json-v1"
                }
            ),
            40,
        )

    def test_lifecycle_snapshot_preserves_failure_and_redacts_error_text(self) -> None:
        source = self.git / "engineering-lifecycle-events" / "event.json"
        source.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "event_id": "id",
                    "execution_id": "id",
                    "command": "review",
                    "outcome": "failed",
                    "exit_code": 2,
                    "error": "sensitive failure output",
                }
            )
        )
        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        self.run_collection()
        data = [
            json.loads(path.read_text())
            for path in (store_root() / "records").glob("*.json")
        ]
        lifecycle = next(item for item in data if item["source"] == "lifecycle-json-v1")
        self.assertEqual(lifecycle["fields"]["outcome"], "failed")
        self.assertNotIn("sensitive failure output", json.dumps(data))

    def test_insecure_destination_and_malformed_source_are_visible(self) -> None:
        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        self.run_collection()
        store_root().chmod(0o755)
        with self.assertRaises(PermissionError):
            self.run_collection("second")
        store_root().chmod(0o700)
        self.source.write_text("{bad json}\n", encoding="utf-8")
        warnings = self.run_collection("third")
        self.assertTrue(any("session source unavailable" in item for item in warnings))

    def test_collector_timeout_is_warning_only(self) -> None:
        errors = io.StringIO()
        with (
            patch(
                "eng_lifecycle.cli.load_config",
                return_value=SimpleNamespace(raw={"observability": {"enabled": True}}),
            ),
            patch("eng_lifecycle.cli.git_dir", return_value=self.git),
            patch(
                "eng_lifecycle.cli.subprocess.run",
                side_effect=subprocess.TimeoutExpired("collector", 0.4),
            ),
            redirect_stderr(errors),
        ):
            self.assertIsNone(
                collect_observability(self.repo, "feature/test", "id", "after")
            )
        self.assertIn("timed out", errors.getvalue())

    def test_scoped_fixture_survives_repeat_and_restore(self) -> None:
        events = [event("session.start", "start", {"sessionId": SESSION})]
        events.extend(
            event(
                "tool.execution_start",
                f"tool-{i}",
                {
                    "toolCallId": f"tool-{i}",
                    "toolName": "view",
                },
            )
            for i in range(609)
        )
        events.extend(
            event(
                "session.usage_record",
                f"usage-event-{i}",
                {
                    "usage": {
                        "model": "model-a",
                        "inputTokens": 1,
                        "accounting": {
                            "usageId": f"usage-{i}",
                            "sourceSessionId": SESSION,
                        },
                    },
                },
            )
            for i in range(404)
        )
        self.write_events(events)
        self.assertEqual(self.run_collection(), [])
        self.assertEqual(self.run_collection("second"), [])
        report = summary()
        self.assertEqual(report["kinds"]["tool.execution_start"], 609)
        self.assertEqual(report["usage_records_by_model"], {"model-a": 404})
        self.assertEqual(report["reported_token_totals"]["inputTokens"], 404)
        restored = self.home / "restored-state"
        destination = restored / "eng-lifecycle" / "observability"
        destination.parent.mkdir(parents=True)
        shutil.copytree(store_root(), destination)
        with patch.dict(os.environ, {"XDG_STATE_HOME": str(restored)}):
            restored_report = summary()
        self.assertEqual(
            restored_report["usage_records_by_model"], report["usage_records_by_model"]
        )
        self.assertEqual(restored_report["kinds"], report["kinds"])


if __name__ == "__main__":
    unittest.main()
