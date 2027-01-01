from __future__ import annotations

import io
import json
import math
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from contextlib import nullcontext, redirect_stderr
from itertools import pairwise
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


def scoped_fixture_events() -> list[dict[str, object]]:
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
    return events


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

    def test_large_session_validation_does_not_prevent_new_events(self) -> None:
        from eng_lifecycle.observability import _session_records

        self.write_events(
            [event("session.start", "start", {"sessionId": SESSION})]
            + [event("unhandled", str(i), {"padding": "x" * 1000000}) for i in range(5)]
        )
        self.run_collection()
        with self.source.open("a", encoding="utf-8") as file:
            file.write(
                json.dumps(event("tool.execution_start", "later", {"toolName": "view"}))
                + "\n"
            )
        clock = [0]

        def tick() -> float:
            clock[0] += 1
            return float(clock[0])

        with patch("eng_lifecycle.observability.time.monotonic", side_effect=tick):
            _session_records(
                SESSION, store_root() / "records", store_root() / "cursors", 4
            )
        self.assertEqual(summary()["kinds"]["tool.execution_start"], 1)

    def test_session_directory_symlink_is_rejected(self) -> None:
        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        target = self.session.with_name("moved")
        self.session.rename(target)
        self.session.symlink_to(target, target_is_directory=True)
        warnings = self.run_collection()
        self.assertTrue(any("PermissionError" in warning for warning in warnings))

    def test_local_session_scan_collects_without_implying_association(self) -> None:
        other = "22345678-1234-4234-8234-123456789abc"
        self.write_events([event("session.start", "start-a", {"sessionId": SESSION})])
        other_dir = self.session.parent / other
        other_dir.mkdir()
        (other_dir / "events.jsonl").write_text(
            json.dumps(event("session.start", "start-b", {"sessionId": other})) + "\n"
        )
        with patch.dict(os.environ, {"ENG_OBSERVABILITY_SESSION_ID": ""}):
            collect(self.repo, self.git, None, "scan-1", "after", 60, True)
            collect(self.repo, self.git, None, "scan-2", "after", 60, True)
        records = [
            json.loads(path.read_text())
            for path in (store_root() / "records").glob("*.json")
        ]
        sessions = {
            item["source_session_id"]
            for item in records
            if item.get("kind") == "session.start"
        }
        self.assertEqual(sessions, {SESSION, other})
        collections = [item for item in records if item.get("kind") == "collection"]
        self.assertTrue(
            all(item["fields"]["session_id"] is None for item in collections)
        )
        self.assertTrue(
            all(
                item["fields"]["session_association"] == "unavailable"
                for item in collections
            )
        )

    def test_local_session_scan_reports_bounded_historical_coverage(self) -> None:
        self.write_events([])
        for session_id in (
            "22345678-1234-4234-8234-123456789abc",
            "32345678-1234-4234-8234-123456789abc",
        ):
            session_directory = self.session.parent / session_id
            session_directory.mkdir()
            (session_directory / "events.jsonl").write_text("", encoding="utf-8")
        with (
            patch(
                "eng_lifecycle.observability._MAX_LOCAL_SESSION_DIRECTORY_ENTRIES",
                2,
            ),
            patch.dict(os.environ, {"ENG_OBSERVABILITY_SESSION_ID": ""}),
        ):
            warnings = collect(
                self.repo, self.git, None, "bounded-scan", "after", 60, True
            )
        self.assertTrue(
            any("directory scan hit its bound" in warning for warning in warnings)
        )

    def test_explicit_session_is_preserved_when_scanning_is_enabled(self) -> None:
        other = "22345678-1234-4234-8234-123456789abc"
        self.write_events([event("session.start", "start-a", {"sessionId": SESSION})])
        other_dir = self.session.parent / other
        other_dir.mkdir()
        (other_dir / "events.jsonl").write_text(
            json.dumps(event("session.start", "start-b", {"sessionId": other})) + "\n"
        )
        collect(self.repo, self.git, None, "explicit-scan", "after", 60, True)
        records = [
            json.loads(path.read_text())
            for path in (store_root() / "records").glob("*.json")
        ]
        session = next(item for item in records if item.get("kind") == "session.start")
        self.assertEqual(session["source_session_id"], SESSION)
        collection = next(item for item in records if item.get("kind") == "collection")
        self.assertEqual(collection["fields"]["session_id"], SESSION)
        self.assertEqual(
            collection["fields"]["session_association"],
            "explicit-environment-unverified",
        )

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

        def collect_session(*args: object) -> tuple[bool, int, int]:
            sessions.append(args)
            clock[0] += 0.3
            return True, 0, 0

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
            for index in range(16):
                collect(self.repo, self.git, None, str(index), "after", 60.0)
        records = [
            json.loads(path.read_text())
            for path in (store_root() / "records").glob("*.json")
        ]
        self.assertEqual(len(sessions), 16)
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

    def test_lifecycle_shard_resumes_after_budget_without_reprocessing_sources(
        self,
    ) -> None:
        from eng_lifecycle import observability

        directory = self.git / "engineering-lifecycle-events"
        paths = []
        for index in range(1000):
            path = directory / f"sharded-{index}.json"
            source_key = observability._digest(str(path.relative_to(self.git)).encode())
            if source_key[0] == "0":
                path.write_text(
                    json.dumps({"schema": 1, "event_id": f"event-{index}"}),
                    encoding="utf-8",
                )
                paths.append(path)
                if len(paths) == 8:
                    break
        self.assertEqual(len(paths), 8)
        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        clock = [0.0]
        write_record = observability._write_record

        def delayed_write(records: Path, record: dict[str, object]) -> None:
            write_record(records, record)
            if record.get("source") == "lifecycle-json-v1":
                clock[0] += 0.35

        collected = []
        with (
            patch(
                "eng_lifecycle.observability.time.monotonic",
                side_effect=lambda: clock[0],
            ),
            patch(
                "eng_lifecycle.observability._write_record",
                side_effect=delayed_write,
            ),
            patch(
                "eng_lifecycle.observability._lifecycle_paths",
                side_effect=lambda *_args: iter(paths),
            ),
        ):
            for index in range(8):
                collect(self.repo, self.git, None, f"bounded-{index}", "after", 1.0)
                captured = [
                    json.loads(path.read_text())
                    for path in (store_root() / "records").glob("*.json")
                    if json.loads(path.read_text()).get("source") == "lifecycle-json-v1"
                ]
                collected.append(len({item["source_id"] for item in captured}))
                if collected[-1] == len(paths):
                    break

        self.assertGreater(collected[0], 0)
        self.assertLess(collected[0], len(paths))
        self.assertEqual(collected[-1], len(paths))
        self.assertTrue(all(left <= right for left, right in pairwise(collected)))

    def test_lifecycle_snapshot_preserves_failure_and_redacts_error_text(self) -> None:
        execution_id = "a" * 32
        source = self.git / "engineering-lifecycle-events" / f"{execution_id}.json"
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
        collect(self.repo, self.git, "feature/test", execution_id, "after", 60.0)
        data = [
            json.loads(path.read_text())
            for path in (store_root() / "records").glob("*.json")
        ]
        lifecycle = next(item for item in data if item["source"] == "lifecycle-json-v1")
        self.assertEqual(lifecycle["fields"]["outcome"], "failed")
        self.assertNotIn("sensitive failure output", json.dumps(data))

    def test_failed_lifecycle_source_remains_eligible_for_retry(self) -> None:
        from eng_lifecycle import observability

        execution_id = "b" * 32
        source = self.git / "engineering-lifecycle-events" / f"{execution_id}.json"
        source.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "event_id": "retry-me",
                    "execution_id": "retry-me",
                    "command": "review",
                    "outcome": "failed",
                    "exit_code": 2,
                }
            ),
            encoding="utf-8",
        )
        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        write_record = observability._write_record

        def fail_lifecycle_record(directory: Path, record: dict[str, object]) -> None:
            if record.get("source") == "lifecycle-json-v1":
                raise OSError("temporary source-store failure")
            write_record(directory, record)

        with patch(
            "eng_lifecycle.observability._write_record",
            side_effect=fail_lifecycle_record,
        ):
            warnings = self.run_collection(execution_id)
        self.assertTrue(
            any("lifecycle source unavailable" in item for item in warnings)
        )
        records = [
            json.loads(path.read_text())
            for path in (store_root() / "records").glob("*.json")
        ]
        self.assertFalse(
            any(item.get("source") == "lifecycle-json-v1" for item in records)
        )

        self.run_collection(execution_id)
        records = [
            json.loads(path.read_text())
            for path in (store_root() / "records").glob("*.json")
        ]
        self.assertTrue(
            any(
                item.get("source") == "lifecycle-json-v1"
                and item.get("fields", {}).get("event_id") == "retry-me"
                for item in records
            )
        )

    def test_integration_event_preserves_interruption_correlations(self) -> None:
        from eng_lifecycle.observability import _lifecycle_record

        source = self.git / "integration-events" / "integration" / "event.json"
        source.parent.mkdir(parents=True)
        source.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "event_type": "interruption_recovered",
                    "details": {
                        "previous_execution_id": "execution-1",
                        "previous_phase": "verify",
                        "completion_event_missing": True,
                        "sensitive": "not preserved",
                    },
                }
            )
        )
        record = _lifecycle_record(source, self.git, "repository")
        self.assertEqual(record["kind"], "integration-events")
        self.assertEqual(
            record["fields"]["details"],
            {
                "previous_execution_id": "execution-1",
                "previous_phase": "verify",
                "completion_event_missing": True,
            },
        )

    def test_insecure_destination_and_malformed_source_are_visible(self) -> None:
        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        self.run_collection()
        store_root().chmod(0o755)
        with self.assertRaises(PermissionError):
            self.run_collection("second")
        store_root().chmod(0o700)
        self.source.write_text(
            "{bad json}\n"
            + json.dumps(event("tool.execution_start", "later", {"toolName": "view"}))
            + "\n",
            encoding="utf-8",
        )
        warnings = self.run_collection("third")
        self.assertTrue(any("source gaps" in item for item in warnings))
        report = summary()
        self.assertEqual(report["kinds"]["source-gap"], 1)
        self.assertEqual(report["kinds"]["tool.execution_start"], 1)

    def test_oversized_event_records_gap_and_preserves_later_events(self) -> None:
        self.source.write_text(
            "x" * (4 * 1024 * 1024 + 128)
            + "\n"
            + json.dumps(event("tool.execution_start", "later", {"toolName": "view"}))
            + "\n",
            encoding="utf-8",
        )
        self.assertTrue(
            any("source gaps" in warning for warning in self.run_collection())
        )
        self.run_collection("second")
        report = summary()
        self.assertEqual(report["kinds"]["source-gap"], 1)
        self.assertEqual(report["kinds"]["tool.execution_start"], 1)

    def test_oversized_event_resumes_across_budgets_without_duplicate_gap(self) -> None:
        from eng_lifecycle.observability import _private_directory, _session_records

        self.source.write_text("x" * (5 * 1024 * 1024 + 19), encoding="utf-8")
        records = store_root() / "records"
        cursors = store_root() / "cursors"
        _private_directory(records)
        _private_directory(cursors)
        with patch(
            "eng_lifecycle.observability.time.monotonic", side_effect=[0.0, 2.0]
        ):
            complete, _, _ = _session_records(SESSION, records, cursors, 1.0)
        self.assertFalse(complete)
        cursor_path = cursors / f"{SESSION}.json"
        cursor = json.loads(cursor_path.read_text())
        self.assertGreater(cursor["offset"], 4 * 1024 * 1024)
        self.assertIsNotNone(cursor["oversized_gap"])

        with self.source.open("a", encoding="utf-8") as file:
            file.write(
                "\n"
                + json.dumps(
                    event("tool.execution_start", "later", {"toolName": "view"})
                )
                + "\n"
            )
        self.run_collection()
        cursor = json.loads(cursor_path.read_text())
        cursor["adapter_revision"] = 0
        cursor_path.write_text(json.dumps(cursor))
        self.run_collection("reimport")
        report = summary()
        self.assertEqual(report["kinds"]["source-gap"], 1)
        self.assertEqual(report["kinds"]["tool.execution_start"], 1)

    def test_nonfinite_usage_records_gap_and_preserves_later_events(self) -> None:
        self.write_events(
            [
                event(
                    "session.usage_record",
                    "invalid",
                    {"usage": {"model": "model-a", "inputTokens": float("inf")}},
                ),
                event("tool.execution_start", "later", {"toolName": "view"}),
            ]
        )
        self.assertTrue(
            any("source gaps" in warning for warning in self.run_collection())
        )
        report = summary()
        self.assertEqual(report["kinds"]["source-gap"], 1)
        self.assertEqual(report["kinds"]["tool.execution_start"], 1)

    def test_deeply_nested_event_records_gap_and_preserves_later_events(self) -> None:
        self.source.write_text(
            "[" * 2000
            + "0"
            + "]" * 2000
            + "\n"
            + json.dumps(event("tool.execution_start", "later", {"toolName": "view"}))
            + "\n",
            encoding="utf-8",
        )
        self.assertTrue(
            any("source gaps" in warning for warning in self.run_collection())
        )
        report = summary()
        self.assertEqual(report["kinds"]["source-gap"], 1)
        self.assertEqual(report["kinds"]["tool.execution_start"], 1)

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

    def test_local_scan_requires_user_opt_in(self) -> None:
        settings = SimpleNamespace(
            raw={"observability": {"enabled": True, "scan_local_sessions": True}}
        )
        with (
            patch("eng_lifecycle.cli.load_config", return_value=settings),
            patch("eng_lifecycle.cli.git_dir", return_value=self.git),
            patch(
                "eng_lifecycle.cli.subprocess.run",
                return_value=SimpleNamespace(stderr="", returncode=0),
            ) as run,
            patch.dict(os.environ, {"ENG_OBSERVABILITY_SCAN_LOCAL_SESSIONS": "0"}),
        ):
            collect_observability(self.repo, None, "first", "after")
            self.assertNotIn("--scan-local-sessions", run.call_args.args[0])
            with patch.dict(os.environ, {"ENG_OBSERVABILITY_SCAN_LOCAL_SESSIONS": "1"}):
                collect_observability(self.repo, None, "second", "after")
            self.assertIn("--scan-local-sessions", run.call_args.args[0])

    def test_worker_rechecks_scan_permission_before_retry(self) -> None:
        from eng_lifecycle import observability_worker

        request = {
            "repository": str(self.repo),
            "git_directory": str(self.git),
            "execution_id": "first",
            "boundary": "after",
            "feature": None,
            "session_id": None,
            "scan_local_sessions": True,
        }
        allowed = SimpleNamespace(
            raw={"observability": {"enabled": True, "scan_local_sessions": True}}
        )
        disabled = SimpleNamespace(raw={"observability": {"enabled": True}})
        with (
            patch(
                "eng_lifecycle.observability_worker.load_config", return_value=allowed
            ) as load,
            patch(
                "eng_lifecycle.observability_worker.observability.collect"
            ) as collect,
            patch.dict(os.environ, {"ENG_OBSERVABILITY_SCAN_LOCAL_SESSIONS": "0"}),
        ):
            with self.assertRaisesRegex(RuntimeError, "user"):
                observability_worker._process(request, store_root())
            load.assert_not_called()
            with patch.dict(os.environ, {"ENG_OBSERVABILITY_SCAN_LOCAL_SESSIONS": "1"}):
                load.return_value = disabled
                with self.assertRaisesRegex(RuntimeError, "repository"):
                    observability_worker._process(request, store_root())
            collect.assert_not_called()

    def test_scan_rechecks_consent_between_chunks_and_releases_lock(self) -> None:
        from eng_lifecycle import observability, observability_worker

        self.source.write_text("pending data\n")
        root = store_root()
        observability._private_directory(root)
        settings = SimpleNamespace(
            raw={"observability": {"enabled": True, "scan_local_sessions": True}}
        )

        def partial(*args: object) -> tuple[bool, int, int]:
            settings.raw["observability"]["scan_local_sessions"] = False
            return False, 0, 0

        with (
            patch.dict(os.environ, {"ENG_OBSERVABILITY_SCAN_LOCAL_SESSIONS": "1"}),
            patch(
                "eng_lifecycle.observability_worker.load_config", return_value=settings
            ),
            patch(
                "eng_lifecycle.observability._session_records", side_effect=partial
            ) as collect,
            patch(
                "eng_lifecycle.observability._read_cursor", return_value={"last": ""}
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "repository"):
                observability_worker._scan_local_sessions(root, self.repo)
            collect.assert_called_once()

        descriptor = observability_worker._lock_file(root, "collector.lock")
        try:
            observability.fcntl.flock(
                descriptor, observability.fcntl.LOCK_EX | observability.fcntl.LOCK_NB
            )
        finally:
            os.close(descriptor)

    def test_session_hook_requires_opt_in_and_discards_prompt(self) -> None:
        from eng_lifecycle.copilot_hook import enqueue_hook

        payload = {
            "hook_event_name": "SessionStart",
            "session_id": SESSION,
            "timestamp": STAMP,
            "cwd": str(self.repo),
            "source": "new",
            "initial_prompt": "private prompt",
        }
        config = self.repo / ".github" / "lifecycle.json"
        config.parent.mkdir()
        config.write_text("{}")
        allowed = SimpleNamespace(raw={"observability": {"enabled": True}})
        with (
            patch("eng_lifecycle.copilot_hook.repository_root", return_value=self.repo),
            patch("eng_lifecycle.copilot_hook.git_dir", return_value=self.git),
            patch("eng_lifecycle.copilot_hook.load_config", return_value=allowed),
            patch("eng_lifecycle.copilot_hook.observability_worker.enqueue") as enqueue,
            patch.dict(os.environ, {"ENG_OBSERVABILITY_SESSION_HOOK": "0"}),
        ):
            enqueue_hook(payload)
            enqueue.assert_not_called()
            with patch.dict(os.environ, {"ENG_OBSERVABILITY_SESSION_HOOK": "1"}):
                enqueue_hook(payload)
        request = enqueue.call_args.args[0]
        self.assertEqual(request["session_id"], SESSION)
        self.assertEqual(request["hook"]["event"], "SessionStart")
        self.assertNotIn("private prompt", json.dumps(request))
        self.assertFalse(request["scan_local_sessions"])

    def test_queued_hook_requires_current_worker_opt_in(self) -> None:
        from eng_lifecycle import observability_worker

        request = {
            "repository": str(self.repo),
            "git_directory": str(self.git),
            "execution_id": "first",
            "boundary": "after",
            "feature": None,
            "session_id": SESSION,
            "scan_local_sessions": False,
            "hook": {"event": "SessionEnd", "timestamp": STAMP, "detail": "abort"},
        }
        with (
            patch.dict(os.environ, {"ENG_OBSERVABILITY_SESSION_HOOK": "0"}),
            patch(
                "eng_lifecycle.observability_worker.observability.collect"
            ) as collect,
        ):
            with self.assertRaisesRegex(RuntimeError, "no longer authorized"):
                observability_worker._process(request, store_root())
            collect.assert_not_called()

    def test_hook_reports_worker_start_failure_without_payload(self) -> None:
        from eng_lifecycle.copilot_hook import main

        errors = io.StringIO()
        with (
            patch.dict(os.environ, {"ENG_OBSERVABILITY_SESSION_HOOK": "1"}),
            patch(
                "sys.stdin", SimpleNamespace(buffer=io.BytesIO(b'{"prompt":"private"}'))
            ),
            patch(
                "eng_lifecycle.copilot_hook.enqueue_hook",
                side_effect=RuntimeError("private"),
            ),
            redirect_stderr(errors),
        ):
            self.assertEqual(main(), 1)
        self.assertIn("RuntimeError", errors.getvalue())
        self.assertNotIn("private", errors.getvalue())

    def test_session_end_hook_persists_metadata_through_worker(self) -> None:
        from eng_lifecycle import observability
        from eng_lifecycle.copilot_hook import enqueue_hook

        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        config = self.repo / ".github" / "lifecycle.json"
        config.parent.mkdir()
        config.write_text(
            (Path(__file__).parents[1] / ".github" / "lifecycle.json").read_text()
        )
        with (
            patch("eng_lifecycle.copilot_hook.repository_root", return_value=self.repo),
            patch("eng_lifecycle.copilot_hook.git_dir", return_value=self.git),
            patch.dict(os.environ, {"ENG_OBSERVABILITY_SESSION_HOOK": "1"}),
        ):
            worker = enqueue_hook(
                {
                    "hook_event_name": "SessionEnd",
                    "session_id": SESSION,
                    "timestamp": STAMP,
                    "cwd": str(self.repo),
                    "reason": "abort",
                    "final_message": "private final message",
                }
            )
            with (store_root() / "worker.lock").open("r") as lock:
                observability.fcntl.flock(lock, observability.fcntl.LOCK_EX)
            self.assertIsNotNone(worker)
            worker.wait(timeout=10)
        report = summary()
        self.assertEqual(report["pending_requests"], 0)
        self.assertEqual(report["kinds"]["SessionEnd"], 1)
        self.assertNotIn(
            "private final message",
            "".join(path.read_text() for path in (store_root() / "records").glob("*")),
        )

    def test_worker_preserves_failed_request_for_retry(self) -> None:
        from eng_lifecycle import observability, observability_worker

        root = store_root()
        observability._private_directory(root)
        pending = root / "pending"
        observability._private_directory(pending)
        request = pending / "request.json"
        observability._atomic_file(request, b'{"schema":1}', replace=False)
        with patch(
            "eng_lifecycle.observability_worker._process",
            side_effect=RuntimeError("test collection failure"),
        ):
            descriptor = observability_worker._lock_file(root, "worker.lock")
            observability.fcntl.flock(descriptor, observability.fcntl.LOCK_EX)
            observability_worker.drain(descriptor)
        retry = root / "retry-next" / request.name
        self.assertFalse(request.exists())
        self.assertTrue(retry.exists())
        self.assertEqual(summary()["pending_requests"], 1)
        self.assertEqual(summary()["latest_worker_result"]["kind"], "worker-failure")
        with patch("eng_lifecycle.observability_worker._process", return_value=[]):
            descriptor = observability_worker._lock_file(root, "worker.lock")
            observability.fcntl.flock(descriptor, observability.fcntl.LOCK_EX)
            observability_worker.drain(descriptor)
        self.assertFalse(retry.exists())
        self.assertEqual(summary()["pending_requests"], 0)
        self.assertEqual(summary()["latest_worker_result"]["kind"], "worker-result")

    def test_worker_drain_is_bounded_and_leaves_backlog_for_recovery(self) -> None:
        from eng_lifecycle import observability, observability_worker

        root = store_root()
        observability._private_directory(root)
        pending = root / "pending"
        observability._private_directory(pending)
        request = {
            "schema": 1,
            "repository": str(self.repo),
            "git_directory": str(self.git),
            "feature": None,
            "boundary": "after",
            "session_id": None,
            "scan_local_sessions": False,
        }
        for index in range(5):
            observability._atomic_file(
                pending / f"request-{index}.json",
                observability._encoded({**request, "execution_id": str(index)}),
                replace=False,
            )
        processed = []
        with (
            patch("eng_lifecycle.observability_worker._MAX_REQUESTS_PER_DRAIN", 2),
            patch(
                "eng_lifecycle.observability_worker._process",
                side_effect=lambda item, _root: (
                    processed.append(item["execution_id"]) or []
                ),
            ),
        ):
            descriptor = observability_worker._lock_file(root, "worker.lock")
            observability.fcntl.flock(descriptor, observability.fcntl.LOCK_EX)
            observability_worker.drain(descriptor)
            self.assertEqual(len(processed), 2)
            self.assertEqual(summary()["pending_requests"], 3)

            descriptor = observability_worker._lock_file(root, "worker.lock")
            observability.fcntl.flock(descriptor, observability.fcntl.LOCK_EX)
            observability_worker.drain(descriptor)
        self.assertEqual(len(processed), 4)
        self.assertEqual(summary()["pending_requests"], 1)

    def test_worker_alternates_fairly_between_new_and_retry_queues(self) -> None:
        from eng_lifecycle import observability, observability_worker

        root = store_root()
        observability._private_directory(root)
        pending = root / "pending"
        retry = root / "retry"
        observability._private_directory(pending)
        observability._private_directory(retry)
        request = {
            "schema": 1,
            "repository": str(self.repo),
            "git_directory": str(self.git),
            "feature": None,
            "boundary": "after",
            "session_id": None,
            "scan_local_sessions": False,
        }
        for index in range(2):
            for directory, kind in ((pending, "new"), (retry, "retry")):
                observability._atomic_file(
                    directory / f"{kind}-{index}.json",
                    observability._encoded(
                        {**request, "execution_id": f"{kind}-{index}"}
                    ),
                    replace=False,
                )
        processed = []
        with patch(
            "eng_lifecycle.observability_worker._process",
            side_effect=lambda item, _root: (
                processed.append(item["execution_id"].split("-")[0]) or []
            ),
        ):
            descriptor = observability_worker._lock_file(root, "worker.lock")
            observability.fcntl.flock(descriptor, observability.fcntl.LOCK_EX)
            observability_worker.drain(descriptor)
        self.assertEqual(processed, ["new", "retry", "new", "retry"])
        self.assertEqual(summary()["pending_requests"], 0)

    def test_worker_retry_rotation_prevents_persistent_prefix_starvation(self) -> None:
        from eng_lifecycle import observability, observability_worker

        root = store_root()
        observability._private_directory(root)
        retry = root / "retry"
        retry_next = root / "retry-next"
        observability._private_directory(retry)
        observability._private_directory(retry_next)
        request = {
            "schema": 1,
            "repository": str(self.repo),
            "git_directory": str(self.git),
            "feature": None,
            "boundary": "after",
            "session_id": None,
            "scan_local_sessions": False,
        }
        for index in range(5):
            observability._atomic_file(
                retry / f"request-{index}.json",
                observability._encoded({**request, "execution_id": f"retry-{index}"}),
                replace=False,
            )
        processed = []

        def process(item: dict[str, object], _root: Path) -> list[str]:
            execution_id = item["execution_id"]
            processed.append(execution_id)
            if execution_id != "retry-4":
                raise RuntimeError("persistent retry failure")
            return []

        real_scandir = os.scandir

        def ordered_scandir(path: str | os.PathLike[str]):
            if Path(path) != retry:
                return real_scandir(path)
            with real_scandir(path) as entries:
                ordered = sorted(entries, key=lambda entry: entry.name)
            return nullcontext(iter(ordered))

        with (
            patch("eng_lifecycle.observability_worker.os.scandir", ordered_scandir),
            patch("eng_lifecycle.observability_worker._process", side_effect=process),
        ):
            descriptor = observability_worker._lock_file(root, "worker.lock")
            observability.fcntl.flock(descriptor, observability.fcntl.LOCK_EX)
            observability_worker.drain(descriptor)
            self.assertEqual(processed, ["retry-0", "retry-1", "retry-2", "retry-3"])
            self.assertTrue((retry / "request-4.json").exists())
            self.assertEqual(len(list(retry_next.glob("*.json"))), 4)

            descriptor = observability_worker._lock_file(root, "worker.lock")
            observability.fcntl.flock(descriptor, observability.fcntl.LOCK_EX)
            observability_worker.drain(descriptor)

        self.assertEqual(processed[-1], "retry-4")
        self.assertEqual(summary()["pending_requests"], 4)

    def test_contended_requests_are_drained_by_later_worker(self) -> None:
        from eng_lifecycle import observability, observability_worker

        self.write_events([event("session.start", "start", {"sessionId": SESSION})])
        root = store_root()
        observability._private_directory(root)
        descriptor = observability_worker._lock_file(root, "worker.lock")
        observability.fcntl.flock(descriptor, observability.fcntl.LOCK_EX)
        request = {
            "schema": 1,
            "repository": str(self.repo),
            "git_directory": str(self.git),
            "feature": None,
            "execution_id": "first",
            "boundary": "after",
            "session_id": SESSION,
            "scan_local_sessions": False,
        }
        try:
            observability_worker.enqueue(request)
            self.assertEqual(summary()["pending_requests"], 1)
        finally:
            os.close(descriptor)
        worker = observability_worker.enqueue({**request, "execution_id": "second"})
        with (root / "worker.lock").open("r") as lock:
            observability.fcntl.flock(lock, observability.fcntl.LOCK_EX)
        self.assertIsNotNone(worker)
        worker.wait(timeout=10)
        report = summary()
        self.assertEqual(report["pending_requests"], 0)
        self.assertEqual(report["kinds"]["collection"], 2)
        self.assertEqual(report["kinds"]["worker-result"], 2)

    def test_scoped_fixture_survives_repeat_and_restore(self) -> None:
        self.write_events(scoped_fixture_events())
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

    def test_scoped_fixture_foreground_collection_p95(self) -> None:
        from eng_lifecycle import observability, observability_worker

        subprocess.run(
            ["git", "init", "--quiet", str(self.repo)],
            check=True,
            capture_output=True,
            text=True,
        )
        self.write_events(scoped_fixture_events())
        config = self.repo / ".github" / "lifecycle.json"
        config.parent.mkdir()
        settings = json.loads(
            (Path(__file__).parents[1] / ".github" / "lifecycle.json").read_text(
                encoding="utf-8"
            )
        )
        settings["observability"] = {"enabled": True}
        config.write_text(json.dumps(settings), encoding="utf-8")

        latencies = []
        for index in range(20):
            started = time.perf_counter()
            collect_observability(self.repo, "feature/test", f"{index:032x}", "after")
            latencies.append(time.perf_counter() - started)

            descriptor = observability_worker._lock_file(store_root(), "worker.lock")
            try:
                observability.fcntl.flock(descriptor, observability.fcntl.LOCK_EX)
            finally:
                os.close(descriptor)

        p95 = sorted(latencies)[math.ceil(0.95 * len(latencies)) - 1]
        print(
            f"Scoped fixture foreground collection p95: {p95:.6f}s "
            f"over {len(latencies)} runs"
        )
        self.assertLessEqual(
            p95,
            1.0,
            f"foreground collection p95 was {p95:.6f}s over {len(latencies)} runs",
        )
        report = summary()
        self.assertEqual(report["kinds"]["tool.execution_start"], 609)
        self.assertEqual(report["usage_records_by_model"], {"model-a": 404})
        self.assertEqual(report["pending_requests"], 0)


if __name__ == "__main__":
    unittest.main()
