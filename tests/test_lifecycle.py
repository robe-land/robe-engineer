from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from eng_lifecycle.cli import (
    main,
    readiness_reuse_context,
    runtime_content_fingerprint,
    storage,
)
from eng_lifecycle.config import LifecycleError, load_config
from eng_lifecycle.evidence import (
    monitor_execution,
    run_command,
    sha256_bytes,
    write_json,
)
from eng_lifecycle.gitops import GitError, git_dir, run_git
from eng_lifecycle.handoff import required_handoff_paths
from eng_lifecycle.integration import approved_candidate
from eng_lifecycle.workspace import workspace_audit


def run(*args: str, cwd: Path | None = None, check: bool = True):
    return subprocess.run(
        args,
        cwd=cwd,
        check=check,
        capture_output=True,
        text=True,
    )


class LifecycleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.repo = self.base / "repo"
        self.bare = self.base / "origin.git"
        self.feature = ""
        self.repo.mkdir()
        run("git", "init", "-b", "develop", cwd=self.repo)
        run("git", "config", "user.name", "Lifecycle Test", cwd=self.repo)
        run("git", "config", "user.email", "lifecycle@example.invalid", cwd=self.repo)
        (self.repo / ".github").mkdir()
        self.write_config()
        (self.repo / "README.md").write_text("initial\n", encoding="utf-8")
        run("git", "add", ".", cwd=self.repo)
        run("git", "commit", "-m", "Initial", cwd=self.repo)
        run("git", "init", "--bare", str(self.bare))
        run("git", "remote", "add", "origin", str(self.bare), cwd=self.repo)
        run("git", "push", "-u", "origin", "develop", cwd=self.repo)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_config(self, readiness: str = "python3 -c \"print('ready')\"") -> None:
        config = {
            "schema": 1,
            "base": "develop",
            "feature_prefix": "feature/",
            "merge_strategy": "merge",
            "commit_gate": {"commands": ['python3 -c "pass"']},
            "readiness_gate": {"commands": [readiness]},
            "focused_verification_gate": {
                "commands": [["python3", "-c", "print('focused output')"]],
                "fingerprint_ignored_inputs": [],
            },
            "integration_gate": {"commands": []},
            "required_ci": [],
            "special_authorization": ["docker", "database"],
        }
        path = self.repo / ".github" / "lifecycle.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config, sort_keys=True, indent=2), encoding="utf-8")

    def start(self) -> int:
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(["start", "--repo", str(self.repo)])
        if result == 0:
            self.feature = json.loads(output.getvalue())["branch"]
        return result

    def commit(self, message: str = "Add feature") -> int:
        path = self.repo / "feature.txt"
        path.write_text("feature\n", encoding="utf-8")
        checkpoint_result, _ = self.checkpoint()
        if checkpoint_result != 0:
            return checkpoint_result
        return main(
            [
                "commit",
                "--repo",
                str(self.repo),
                "--message",
                message,
                "--path",
                "feature.txt",
            ]
        )

    def commit_paths(self, *paths: str, message: str = "Add feature") -> int:
        checkpoint_result, _ = self.checkpoint()
        if checkpoint_result != 0:
            return checkpoint_result
        args = [
            "commit",
            "--repo",
            str(self.repo),
            "--message",
            message,
        ]
        for path in paths:
            args.extend(["--path", path])
        return main(args)

    def configure_visual_gate(
        self, *, screenshot_passed: bool = True, layout_passed: bool = True
    ) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        baseline_path = "tests/visual/baselines/guest.png"
        baseline = b"approved visual baseline"
        (self.repo / "tests/visual/baselines").mkdir(parents=True)
        (self.repo / "tests/visual/fonts").mkdir(parents=True)
        (self.repo / ".visual").mkdir()
        (self.repo / "tests/visual/baselines/guest.png").write_bytes(baseline)
        (self.repo / "playwright.config.json").write_text(
            '{"browser":"chromium"}\n', encoding="utf-8"
        )
        (self.repo / "tests/visual/fixtures.json").write_text(
            '{"identity":"guest"}\n', encoding="utf-8"
        )
        (self.repo / "tests/visual/fonts/test.woff2").write_bytes(b"test font")
        config["visual_verification_gate"] = {
            "ui_paths": ["src/ui"],
            "baseline_paths": ["tests/visual/baselines"],
            "baseline_manifest": "tests/visual/baselines/manifest.json",
            "configuration_paths": [
                "playwright.config.json",
                "tests/visual/fixtures.json",
                "tests/visual/fonts",
                ".visual/verify.py",
            ],
            "environment": {
                "browser": "chromium",
                "browser_version": "1.50.0",
                "viewport": {"width": 1280, "height": 800},
                "locale": "en-US",
                "timezone": "UTC",
                "color_scheme": "light",
                "device_scale_factor": 1,
                "reduced_motion": "reduce",
                "fixture_set": "tests/visual/fixtures.json",
                "font_files": ["tests/visual/fonts/test.woff2"],
            },
            "required_scenarios": [
                {
                    "id": "guest-home",
                    "route": "/",
                    "identity": "guest",
                    "business_state": "empty",
                    "baseline_path": baseline_path,
                }
            ],
            "commands": [["python3", ".visual/verify.py"]],
        }
        manifest_path = self.repo / "tests/visual/baselines/manifest.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "version": "2026.1",
                    "files": {baseline_path: sha256_bytes(baseline)},
                },
                sort_keys=True,
            ),
            encoding="utf-8",
        )
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )
        report_script = f"""import hashlib, json, subprocess

def git(*args):
    return subprocess.check_output(["git", *args]).decode().strip()

def blob(revision, path):
    return subprocess.check_output(["git", "show", f"{{revision}}:{{path}}"])

def sha(value):
    return hashlib.sha256(value).hexdigest()

base = git("rev-parse", "develop")
gate = json.loads(blob(base, ".github/lifecycle.json"))["visual_verification_gate"]
manifest_raw = blob(base, gate["baseline_manifest"])
manifest = json.loads(manifest_raw)
fingerprints = {{}}
for path in gate["configuration_paths"]:
    entries = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", "-z", "HEAD", "--", path]
    ).decode().split(chr(0))
    for entry in filter(None, entries):
        fingerprints[entry] = sha(blob("HEAD", entry))
configuration = json.dumps(
    {{"files": dict(sorted(fingerprints.items()))}},
    sort_keys=True,
    separators=(",", ":"),
    ensure_ascii=False,
).encode()
scenario = gate["required_scenarios"][0]
report = {{
    "schema": 1,
    "result": "passed",
    "candidate_commit": git("rev-parse", "HEAD"),
    "candidate_tree": git("rev-parse", "HEAD^{{tree}}"),
    "baseline": {{
        "version": manifest["version"],
        "manifest_sha256": sha(manifest_raw),
        "source_commit": base,
    }},
    "verification_config_sha256": sha(configuration),
    "environment": gate["environment"],
    "scenarios": [{{
        **scenario,
        "screenshot_passed": {screenshot_passed!r},
        "layout": {{
            "no_clipping": True,
            "no_overflow": {layout_passed!r},
            "required_elements_visible": True,
        }},
    }}],
}}
print(json.dumps(report, sort_keys=True))
"""
        (self.repo / ".visual/verify.py").write_text(report_script, encoding="utf-8")
        run("git", "add", ".", cwd=self.repo)
        run("git", "commit", "-m", "Configure visual verification", cwd=self.repo)
        run("git", "push", "origin", "develop", cwd=self.repo)

    def update_visual_baseline(self) -> tuple[str, str]:
        path = "tests/visual/baselines/guest.png"
        baseline = b"updated visual baseline"
        (self.repo / path).write_bytes(baseline)
        manifest_path = self.repo / "tests/visual/baselines/manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["version"] = "2026.2"
        manifest["files"][path] = sha256_bytes(baseline)
        manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
        return path, "tests/visual/baselines/manifest.json"

    def review(self, criteria: str = "Criterion A\nCriterion B\n") -> tuple[int, Path]:
        path = self.base / "acceptance.txt"
        path.write_text(criteria, encoding="utf-8")
        result = main(
            [
                "review",
                "--repo",
                str(self.repo),
                "--feature",
                self.feature,
                "--criteria-file",
                str(path),
            ]
        )
        return result, path

    def approve(self, criteria: Path, message: str = "APPROVED") -> int:
        architecture_review = (
            storage(self.repo, self.feature) / "architecture-review.json"
        )
        if not architecture_review.is_file():
            review_result = main(
                [
                    "architecture-review",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                    "--decision",
                    "accepted",
                    "--reviewer",
                    "Lifecycle Test",
                    "--evidence",
                    "Reviewed candidate architecture and recorded findings.",
                ]
            )
            if review_result != 0:
                return review_result
        return main(
            [
                "approve",
                "--repo",
                str(self.repo),
                "--feature",
                self.feature,
                "--criteria-file",
                str(criteria),
                "--message",
                message,
            ]
        )

    def checkpoint(
        self,
        *,
        feature: str | None = None,
        completed: tuple[str, ...] = (),
        remaining: tuple[str, ...] = (),
        blockers: tuple[str, ...] = (),
        next_action: str = "Continue implementation",
        path_dispositions: tuple[dict[str, str], ...] | None = None,
        auto_dispose: bool = True,
    ) -> tuple[int, dict[str, object]]:
        audit = workspace_audit(self.repo, [self.repo])
        if auto_dispose:
            required, _ = required_handoff_paths(self.repo, "develop", audit)
            automatic = {
                (item["worktree"], item["path"]): {
                    **item,
                    "task": "test-feature",
                    "disposition": "include",
                    "reason": "Owned by the lifecycle test fixture",
                }
                for item in required
            }
            for item in path_dispositions or ():
                automatic[(item["worktree"], item["path"])] = item
            path_dispositions = tuple(automatic[key] for key in sorted(automatic))
        elif path_dispositions is None:
            path_dispositions = ()
        args = [
            "checkpoint",
            "--repo",
            str(self.repo),
            "--feature",
            feature or self.feature,
            "--next-action",
            next_action,
        ]
        for value in completed:
            args.extend(["--completed", value])
        for value in remaining:
            args.extend(["--remaining", value])
        for value in blockers:
            args.extend(["--blocker", value])
        for disposition in path_dispositions or ():
            args.extend(["--path-disposition", json.dumps(disposition)])
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(args)
        return result, json.loads(output.getvalue()) if output.getvalue() else {}

    def continue_feature(
        self, feature: str | None = None
    ) -> tuple[int, dict[str, object]]:
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(
                [
                    "continue",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    feature or self.feature,
                ]
            )
        return result, json.loads(output.getvalue()) if output.getvalue() else {}

    def focused_verify(
        self, feature: str | None = None
    ) -> tuple[int, dict[str, object]]:
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(
                [
                    "verify-focused",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    feature or self.feature,
                ]
            )
        return result, json.loads(output.getvalue()) if output.getvalue() else {}

    def set_focused_commands(self, *commands: list[str]) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        gate = config["focused_verification_gate"]
        ignored_inputs = gate.get("fingerprint_ignored_inputs", [])
        config["focused_verification_gate"] = {
            "commands": list(commands),
            "fingerprint_ignored_inputs": ignored_inputs,
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )

    def set_focused_ignored_inputs(self, *paths: str) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["focused_verification_gate"]["fingerprint_ignored_inputs"] = list(paths)
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )

    def test_continue_reports_and_preserves_feature_owned_changes(self) -> None:
        self.assertEqual(self.start(), 0)
        path = self.repo / "feature.txt"
        path.write_text("pending feature work\n", encoding="utf-8")
        before = path.read_text(encoding="utf-8")
        result, report = self.continue_feature()

        self.assertEqual(result, 0)
        self.assertFalse(report["worktree_clean"])
        self.assertFalse(report["ownership_verified"])
        self.assertTrue(any("feature.txt" in change for change in report["changes"]))
        self.assertEqual(path.read_text(encoding="utf-8"), before)

    @unittest.skipUnless(os.name == "posix", "requires POSIX locks and FIFO")
    def test_continue_monitors_running_check_and_ignores_completed_execution(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        git_directory = git_dir(self.repo)
        execution_id = "a" * 32
        fifo = self.base / "check-input"
        os.mkfifo(fifo)
        child_started = threading.Event()
        results: list[dict[str, object]] = []

        def capture_write(path: Path, value: dict[str, object]) -> str:
            digest = write_json(path, value)
            if path.name == f"{execution_id}.json" and value.get("child"):
                child_started.set()
            return digest

        def run_check() -> None:
            with monitor_execution(
                git_directory,
                execution_id,
                "review",
                self.repo,
                self.feature,
                "2026-01-01T00:00:00+00:00",
            ):
                results.append(
                    run_command(
                        self.repo,
                        [
                            sys.executable,
                            "-c",
                            "import sys; open(sys.argv[1]).read(1); print('done')",
                            str(fifo),
                        ],
                        non_interactive=True,
                    )
                )
                write_json(
                    git_directory
                    / "engineering-lifecycle-events"
                    / f"{execution_id}.json",
                    {
                        "schema": 1,
                        "event_id": execution_id,
                        "execution_id": execution_id,
                        "command": "review",
                        "repository": str(self.repo),
                        "feature": self.feature,
                        "started_at": "2026-01-01T00:00:00+00:00",
                        "ended_at": "2026-01-01T00:00:01+00:00",
                        "duration_seconds": 1,
                        "outcome": "succeeded",
                        "exit_code": 0,
                        "error": None,
                    },
                )

        with patch("eng_lifecycle.evidence.write_json", side_effect=capture_write):
            worker = threading.Thread(target=run_check)
            worker.start()
            started = child_started.wait(10)
            try:
                self.assertTrue(started, "check process did not start")
                status, report = self.continue_feature()
                self.assertEqual(status, 0)
                self.assertEqual(len(report["unfinished_executions"]), 1)
                execution = report["unfinished_executions"][0]
                self.assertEqual(execution["classification"], "running")
                self.assertEqual(execution["command"], "review")
                self.assertIsInstance(execution["child"]["pid"], int)
                self.assertEqual(execution["child_liveness"], "present_or_reused")
            finally:
                if started:
                    with fifo.open("w", encoding="utf-8") as release:
                        release.write("x")
                worker.join(10)
            self.assertFalse(worker.is_alive())
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["exit_code"], 0)
        self.assertEqual(results[0]["stdout"], "done\n")
        status, report = self.continue_feature()
        self.assertEqual(status, 0)
        self.assertEqual(report["unfinished_executions"], [])

    @unittest.skipUnless(os.name == "posix", "requires POSIX locks")
    def test_continue_classifies_abrupt_coordinator_exit(self) -> None:
        self.assertEqual(self.start(), 0)
        execution_id = "b" * 32
        script = (
            "import sys\n"
            "from pathlib import Path\n"
            "from eng_lifecycle import evidence\n"
            "observe = evidence.observe_child\n"
            "def notify(pid):\n"
            "    observe(pid)\n"
            "    if pid is not None:\n"
            "        print('child-started', flush=True)\n"
            "evidence.observe_child = notify\n"
            "with evidence.monitor_execution(Path(sys.argv[1]), sys.argv[2], 'review', "
            "Path(sys.argv[3]), sys.argv[4], '2026-01-01T00:00:00+00:00'):\n"
            "    evidence.run_command(Path(sys.argv[3]), "
            "[sys.executable, '-c', 'import sys; sys.stdin.read(1)'])\n"
        )
        with subprocess.Popen(
            [
                sys.executable,
                "-c",
                script,
                str(git_dir(self.repo)),
                execution_id,
                str(self.repo),
                self.feature,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as process:
            self.assertEqual(process.stdout.readline(), "child-started\n")
            try:
                status, report = self.continue_feature()
                self.assertEqual(status, 0)
                self.assertEqual(
                    report["unfinished_executions"][0]["classification"], "running"
                )
                process.terminate()
                process.wait(timeout=10)
                status, report = self.continue_feature()
                self.assertEqual(status, 0)
                execution = report["unfinished_executions"][0]
                self.assertEqual(
                    execution["classification"], "interrupted_or_completion_unrecorded"
                )
                self.assertEqual(execution["execution_id"], execution_id)
                self.assertEqual(execution["child_liveness"], "present_or_reused")
            finally:
                process.stdin.write("x")
                process.stdin.flush()

    def test_continue_reports_unknown_liveness_without_posix_locks(self) -> None:
        self.assertEqual(self.start(), 0)
        with (
            patch("eng_lifecycle.evidence.fcntl", None),
            redirect_stderr(io.StringIO()),
            monitor_execution(
                git_dir(self.repo),
                "c" * 32,
                "review",
                self.repo,
                self.feature,
                "2026-01-01T00:00:00+00:00",
            ),
        ):
            status, report = self.continue_feature()
        self.assertEqual(status, 0)
        self.assertEqual(
            report["unfinished_executions"][0]["classification"], "liveness_unknown"
        )

    @unittest.skipUnless(os.name == "posix", "requires POSIX locks")
    def test_execution_status_remains_available_during_git_operation(self) -> None:
        self.assertEqual(self.start(), 0)
        git_directory = git_dir(self.repo)
        with monitor_execution(
            git_directory,
            "d" * 32,
            "commit",
            self.repo,
            self.feature,
            "2026-01-01T00:00:00+00:00",
        ):
            (git_directory / "index.lock").write_text("", encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                result = main(
                    [
                        "execution-status",
                        "--repo",
                        str(self.repo),
                        "--feature",
                        self.feature,
                    ]
                )
        self.assertEqual(result, 0)
        report = json.loads(output.getvalue())
        self.assertEqual(
            report["unfinished_executions"][0]["classification"], "running"
        )

    @unittest.skipUnless(os.name == "posix", "requires POSIX locks")
    def test_invalid_completion_event_does_not_hide_unfinished_execution(self) -> None:
        self.assertEqual(self.start(), 0)
        git_directory = git_dir(self.repo)
        execution_id = "e" * 32
        event_path = (
            git_directory / "engineering-lifecycle-events" / f"{execution_id}.json"
        )
        event_path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "schema": 1,
            "event_id": execution_id,
            "execution_id": execution_id,
            "command": "review",
            "repository": str(self.repo),
            "feature": self.feature,
            "started_at": "2026-01-01T00:00:00+00:00",
            "ended_at": "2026-01-01T00:00:01+00:00",
            "duration_seconds": 1,
            "outcome": "failed",
            "exit_code": 2,
            "error": "check failed",
        }
        with monitor_execution(
            git_directory,
            execution_id,
            "review",
            self.repo,
            self.feature,
            "2026-01-01T00:00:00+00:00",
        ):
            for contents in (
                b"\xff",
                b'{"execution_id": "wrong"}',
                json.dumps({**event, "repository": "/other"}).encode(),
                json.dumps({**event, "feature": "feature/other"}).encode(),
                json.dumps({**event, "outcome": "succeeded"}).encode(),
            ):
                with self.subTest(contents=contents):
                    event_path.write_bytes(contents)
                    status, report = self.continue_feature()
                    self.assertEqual(status, 0)
                    execution = report["unfinished_executions"][0]
                    self.assertEqual(
                        execution["classification"], "invalid_completion_event"
                    )
                    self.assertEqual(execution["coordinator_liveness"], "running")
                    self.assertIn("completion event", execution["error"])
            write_json(event_path, event)
            status, report = self.continue_feature()
            self.assertEqual(status, 0)
            self.assertEqual(report["unfinished_executions"], [])

    @unittest.skipUnless(os.name == "posix", "requires POSIX locks")
    def test_invalid_running_state_is_reported_without_hiding_other_work(self) -> None:
        self.assertEqual(self.start(), 0)
        git_directory = git_dir(self.repo)
        invalid_id = "e" * 32
        valid_id = "f" * 32
        directory = git_directory / "engineering-lifecycle-running"
        with (
            monitor_execution(
                git_directory,
                invalid_id,
                "review",
                self.repo,
                self.feature,
                "2026-01-01T00:00:00+00:00",
            ),
            monitor_execution(
                git_directory,
                valid_id,
                "commit",
                self.repo,
                self.feature,
                "2026-01-01T00:00:00+00:00",
            ),
        ):
            invalid_path = directory / f"{invalid_id}.json"
            original = json.loads(invalid_path.read_text(encoding="utf-8"))
            malformed_records = (
                b"\xff",
                json.dumps({**original, "schema": 2}).encode(),
                json.dumps(
                    {key: value for key, value in original.items() if key != "feature"}
                ).encode(),
                json.dumps({**original, "feature": ""}).encode(),
                json.dumps({**original, "feature": "   "}).encode(),
                json.dumps(
                    {**original, "feature": None, "coordinator_pid": "123"}
                ).encode(),
                json.dumps({**original, "coordinator_pid": "123"}).encode(),
                json.dumps({**original, "execution_id": valid_id}).encode(),
                json.dumps({**original, "repository": "/other"}).encode(),
                json.dumps({**original, "started_at": "now"}).encode(),
                json.dumps(
                    {
                        **original,
                        "child": {
                            "pid": 2**100,
                            "observed_at": "2026-01-01T00:00:00+00:00",
                        },
                    }
                ).encode(),
            )
            for contents in malformed_records:
                with self.subTest(contents=contents):
                    invalid_path.write_bytes(contents)
                    status, report = self.continue_feature()
                    self.assertEqual(status, 0)
                    executions = {
                        entry["execution_id"]: entry
                        for entry in report["unfinished_executions"]
                    }
                    self.assertEqual(
                        executions[invalid_id]["classification"],
                        "invalid_running_record",
                    )
                    self.assertEqual(executions[valid_id]["classification"], "running")

    def test_child_record_failure_drains_output_before_reporting_error(self) -> None:
        script = (
            "import sys\n"
            "from pathlib import Path\n"
            "from unittest.mock import patch\n"
            "from eng_lifecycle.evidence import run_command\n"
            "with patch('eng_lifecycle.evidence.observe_child', "
            "side_effect=OSError('recording failed')):\n"
            "    try:\n"
            "        run_command(Path.cwd(), [sys.executable, '-c', "
            "\"import sys; sys.stdout.write('x' * 1048576); "
            "sys.stderr.write('y' * 1048576)\"])\n"
            "    except OSError as error:\n"
            "        print(error)\n"
            "    else:\n"
            "        raise AssertionError('monitoring failure was not reported')\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=self.repo,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "recording failed")

    def test_execution_status_reports_directory_access_failure(self) -> None:
        self.assertEqual(self.start(), 0)
        args = [
            "execution-status",
            "--repo",
            str(self.repo),
            "--feature",
            self.feature,
        ]
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(args), 0)
        self.assertEqual(json.loads(output.getvalue())["unfinished_executions"], [])

        errors = io.StringIO()
        with (
            patch(
                "eng_lifecycle.evidence.Path.iterdir",
                side_effect=PermissionError("monitor directory unreadable"),
            ),
            redirect_stderr(errors),
        ):
            self.assertEqual(main(args), 2)
        self.assertIn("monitor directory unreadable", errors.getvalue())

    @unittest.skipUnless(os.name == "posix", "requires POSIX locks")
    def test_missing_execution_lock_is_reported_explicitly(self) -> None:
        self.assertEqual(self.start(), 0)
        git_directory = git_dir(self.repo)
        execution_id = "e" * 32
        with monitor_execution(
            git_directory,
            execution_id,
            "review",
            self.repo,
            self.feature,
            "2026-01-01T00:00:00+00:00",
        ):
            (
                git_directory / "engineering-lifecycle-running" / f"{execution_id}.lock"
            ).unlink()
            status, report = self.continue_feature()
        self.assertEqual(status, 0)
        self.assertEqual(
            report["unfinished_executions"][0]["classification"], "invalid_lock"
        )

    def test_checkpoint_saves_and_retrieves_uncommitted_work(self) -> None:
        self.assertEqual(self.start(), 0)
        path = self.repo / "feature.txt"
        path.write_text("pending feature work\n", encoding="utf-8")
        before = path.read_bytes()

        result, saved = self.checkpoint(
            completed=("Added the first behavior",),
            remaining=("Handle the empty input case",),
            blockers=("Waiting for a test fixture",),
            next_action="Add the empty-input test",
        )
        self.assertEqual(result, 0)
        self.assertEqual(saved["branch"], self.feature)
        self.assertRegex(saved["checkpoint_id"], r"^[0-9a-f]{32}$")
        self.assertEqual(saved["completed_work"], ["Added the first behavior"])
        self.assertEqual(saved["remaining_work"], ["Handle the empty input case"])
        self.assertEqual(saved["known_blockers"], ["Waiting for a test fixture"])
        self.assertFalse(saved["recorded_git_state"]["worktree_clean"])
        self.assertRegex(saved["workspace_audit_id"], r"^[0-9a-f]{32}$")
        self.assertGreaterEqual(saved["workspace_audit_duration_seconds"], 0)
        self.assertEqual(
            saved["path_dispositions"][0]["path"],
            "feature.txt",
        )
        self.assertEqual(saved["recorded_git_state"]["changed_paths"], ["feature.txt"])
        self.assertEqual(path.read_bytes(), before)

        result, continued = self.continue_feature()
        checkpoint = continued["latest_checkpoint"]
        self.assertEqual(result, 0)
        self.assertEqual(checkpoint["checkpoint_id"], saved["checkpoint_id"])
        self.assertEqual(
            checkpoint["recorded_git_state"], checkpoint["current_git_state"]
        )
        self.assertTrue(checkpoint["git_state_matches"])
        self.assertTrue(continued["ownership_verified"])
        events = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in (git_dir(self.repo) / "engineering-lifecycle-events").glob(
                "*.json"
            )
        ]
        self.assertEqual(len(events), 2)
        checkpoint_event = next(
            event for event in events if event["command"] == "checkpoint"
        )
        self.assertEqual(checkpoint_event["outcome"], "succeeded")
        self.assertGreaterEqual(checkpoint_event["duration_seconds"], 0)
        self.assertEqual(path.read_bytes(), before)

    def test_checkpoint_requires_explicit_path_owner_and_disposition(self) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "unassigned.txt").write_text("pending\n", encoding="utf-8")
        error = io.StringIO()
        with redirect_stderr(error):
            result, saved = self.checkpoint(auto_dispose=False)

        self.assertEqual(result, 2)
        self.assertEqual(saved, {})
        self.assertIn("explicit task owner and disposition", error.getvalue())
        self.assertFalse((storage(self.repo, self.feature) / "checkpoints").exists())

        events = list(
            (git_dir(self.repo) / "engineering-lifecycle-events").glob("*.json")
        )
        event = json.loads(events[-1].read_text(encoding="utf-8"))
        self.assertEqual(event["command"], "checkpoint")
        self.assertEqual(event["outcome"], "failed")
        self.assertGreaterEqual(event["duration_seconds"], 0)

    def test_failed_lifecycle_operation_is_preserved_without_session_source(
        self,
    ) -> None:
        from eng_lifecycle.observability import fcntl, store_root

        self.assertEqual(self.start(), 0)
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["observability"] = {"enabled": True}
        config_path.write_text(json.dumps(config), encoding="utf-8")
        with patch.dict(
            os.environ,
            {
                "XDG_STATE_HOME": str(self.base / "state"),
                "ENG_OBSERVABILITY_SESSION_ID": "invalid",
            },
        ):
            errors = io.StringIO()
            with redirect_stderr(errors):
                result = main(
                    [
                        "checkpoint",
                        "--repo",
                        str(self.repo),
                        "--feature",
                        self.feature,
                        "--next-action",
                        "continue",
                    ]
                )
            self.assertEqual(result, 2)
            self.assertIsNotNone(fcntl)
            with (store_root() / "worker.lock").open("r") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
            records = [
                json.loads(path.read_text(encoding="utf-8"))
                for path in (store_root() / "records").glob("*.json")
            ]
        self.assertTrue(
            any(
                record.get("source") == "lifecycle-json-v1"
                and record.get("fields", {}).get("command") == "checkpoint"
                and record.get("fields", {}).get("outcome") == "failed"
                for record in records
            )
        )
        self.assertTrue(
            any(record.get("kind") == "worker-failure" for record in records)
        )

    def test_checkpoint_audits_linked_worktree_and_accepts_preserve_disposition(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        linked = self.base / "linked"
        run("git", "worktree", "add", "--detach", str(linked), cwd=self.repo)
        (linked / "local-settings.json").write_text("keep\n", encoding="utf-8")
        disposition = {
            "worktree": str(linked.resolve()),
            "path": "local-settings.json",
            "task": "workspace-local",
            "disposition": "preserve",
            "reason": "Keep unrelated local configuration out of this feature",
        }

        result, saved = self.checkpoint(
            path_dispositions=(disposition,),
            auto_dispose=False,
        )

        self.assertEqual(result, 0)
        self.assertEqual(
            saved["path_dispositions"],
            [{**disposition, "worktree": str(linked.resolve())}],
        )
        snapshot_path = (
            git_dir(self.repo)
            / "engineering-lifecycle"
            / "workspace-audits"
            / f"{saved['workspace_audit_id']}.json"
        )
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        self.assertTrue(snapshot["complete"])
        self.assertTrue(
            any(
                worktree["path"] == str(linked.resolve())
                for repository in snapshot["repositories"]
                for worktree in repository["worktrees"]
            )
        )

    def test_review_cannot_bypass_handoff_with_a_raw_commit(self) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "feature.txt").write_text(
            "committed outside CLI\n", encoding="utf-8"
        )
        run("git", "add", "feature.txt", cwd=self.repo)
        run("git", "commit", "-m", "Raw feature commit", cwd=self.repo)
        workspace_audit(self.repo, [self.repo])
        criteria = self.base / "acceptance.txt"
        criteria.write_text("Candidate remains correct\n", encoding="utf-8")
        args = [
            "review",
            "--repo",
            str(self.repo),
            "--feature",
            self.feature,
            "--criteria-file",
            str(criteria),
        ]
        error = io.StringIO()
        with redirect_stderr(error):
            result = main(args)

        self.assertEqual(result, 2)
        self.assertIn("requires a checkpoint", error.getvalue())
        self.assertFalse((storage(self.repo, self.feature) / "evidence.json").exists())

        result, _ = self.checkpoint()
        self.assertEqual(result, 0)
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(args), 0)
        evidence = json.loads(
            (storage(self.repo, self.feature) / "evidence.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            evidence["handoff"]["checkpoint_id"],
            self.continue_feature()[1]["latest_checkpoint"]["checkpoint_id"],
        )

    def test_review_rejects_a_path_added_after_the_latest_checkpoint(self) -> None:
        self.assertEqual(self.start(), 0)
        result, _ = self.checkpoint()
        self.assertEqual(result, 0)
        linked = self.base / "linked-after-checkpoint"
        run("git", "worktree", "add", "--detach", str(linked), cwd=self.repo)
        (linked / "later.txt").write_text("new path\n", encoding="utf-8")
        criteria = self.base / "acceptance.txt"
        criteria.write_text("Candidate remains correct\n", encoding="utf-8")

        error = io.StringIO()
        with redirect_stderr(error):
            result = main(
                [
                    "review",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            )

        self.assertEqual(result, 2)
        self.assertIn("Workspace changed after the latest checkpoint", error.getvalue())

    def test_resume_from_base_rejects_workspace_path_added_after_checkpoint(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        result, _ = self.checkpoint()
        self.assertEqual(result, 0)
        linked = self.base / "linked-after-checkpoint"
        run("git", "worktree", "add", "--detach", str(linked), cwd=self.repo)
        (linked / "later.txt").write_text("new path\n", encoding="utf-8")
        run("git", "switch", "develop", cwd=self.repo)
        criteria = self.base / "acceptance.txt"
        criteria.write_text("Candidate remains correct\n", encoding="utf-8")

        error = io.StringIO()
        with (
            patch("eng_lifecycle.integration.integrate") as integrate,
            redirect_stderr(error),
        ):
            result = main(
                [
                    "resume",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            )

        self.assertEqual(result, 2)
        self.assertIn("Workspace changed after the latest checkpoint", error.getvalue())
        integrate.assert_not_called()

    def test_commit_refuses_a_path_marked_preserve_without_staging_it(self) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "local-settings.json").write_text("keep\n", encoding="utf-8")
        disposition = {
            "worktree": str(self.repo.resolve()),
            "path": "local-settings.json",
            "task": "workspace-local",
            "disposition": "preserve",
            "reason": "Keep local configuration outside this feature",
        }
        result, _ = self.checkpoint(
            path_dispositions=(disposition,),
            auto_dispose=False,
        )
        self.assertEqual(result, 0)
        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        error = io.StringIO()
        with redirect_stderr(error):
            result = main(
                [
                    "commit",
                    "--repo",
                    str(self.repo),
                    "--message",
                    "Must not include local settings",
                    "--path",
                    "local-settings.json",
                ]
            )

        self.assertEqual(result, 2)
        self.assertIn("not assigned include", error.getvalue())
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        self.assertEqual(
            run(
                "git", "diff", "--cached", "--quiet", cwd=self.repo, check=False
            ).returncode,
            0,
        )

    def test_checkpoint_preserves_ordinary_filename_containing_arrow(self) -> None:
        self.assertEqual(self.start(), 0)
        path = self.repo / "ordinary -> filename.txt"
        path.write_text("untracked\n", encoding="utf-8")

        result, saved = self.checkpoint(remaining=("Track the new file",))

        self.assertEqual(result, 0)
        self.assertEqual(
            saved["recorded_git_state"]["changed_paths"],
            ["ordinary -> filename.txt"],
        )

    def test_checkpoint_includes_both_paths_for_actual_rename(self) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "old file.txt").write_text("rename content\n", encoding="utf-8")
        run("git", "add", "old file.txt", cwd=self.repo)
        run("git", "commit", "-m", "Add rename source", cwd=self.repo)
        run("git", "mv", "old file.txt", "new file.txt", cwd=self.repo)

        result, saved = self.checkpoint(remaining=("Review the renamed file",))

        self.assertEqual(result, 0)
        self.assertEqual(
            set(saved["recorded_git_state"]["changed_paths"]),
            {"old file.txt", "new file.txt"},
        )

    def test_checkpoint_preserves_whitespace_and_special_characters_in_paths(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        paths = ("space dir/odd\t#[]%.txt", "unicode-é.txt")
        for value in paths:
            path = self.repo / value
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("untracked\n", encoding="utf-8")

        result, saved = self.checkpoint(remaining=("Review special paths",))

        self.assertEqual(result, 0)
        self.assertEqual(set(saved["recorded_git_state"]["changed_paths"]), set(paths))

    def test_checkpoint_history_is_preserved_and_isolated_by_feature(self) -> None:
        self.assertEqual(self.start(), 0)
        first_result, first = self.checkpoint(completed=("First increment",))
        second_result, second = self.checkpoint(completed=("Second increment",))
        self.assertEqual((first_result, second_result), (0, 0))
        first_directory = storage(self.repo, self.feature) / "checkpoints"
        self.assertEqual(len(list(first_directory.glob("*.json"))), 2)

        other_feature = "feature/other"
        run("git", "switch", "-c", other_feature, cwd=self.repo)
        other_result, other = self.checkpoint(
            feature=other_feature, completed=("Independent feature",)
        )
        self.assertEqual(other_result, 0)
        self.assertNotEqual(
            storage(self.repo, self.feature), storage(self.repo, other_feature)
        )

        run("git", "switch", self.feature, cwd=self.repo)
        result, continued = self.continue_feature()
        self.assertEqual(result, 0)
        self.assertEqual(
            continued["latest_checkpoint"]["checkpoint_id"],
            second["checkpoint_id"],
        )
        self.assertNotEqual(
            continued["latest_checkpoint"]["checkpoint_id"],
            first["checkpoint_id"],
        )

        run("git", "switch", other_feature, cwd=self.repo)
        result, continued = self.continue_feature(other_feature)
        self.assertEqual(result, 0)
        self.assertEqual(
            continued["latest_checkpoint"]["checkpoint_id"],
            other["checkpoint_id"],
        )

    def test_checkpoint_reports_changed_head_separately_from_recorded_state(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        result, saved = self.checkpoint(remaining=("Finish the change",))
        self.assertEqual(result, 0)
        (self.repo / "later.txt").write_text(
            "committed after checkpoint\n", encoding="utf-8"
        )
        run("git", "add", "later.txt", cwd=self.repo)
        run("git", "commit", "-m", "Commit after checkpoint", cwd=self.repo)

        result, continued = self.continue_feature()
        checkpoint = continued["latest_checkpoint"]
        self.assertEqual(result, 0)
        self.assertEqual(
            checkpoint["recorded_git_state"]["head"],
            saved["recorded_git_state"]["head"],
        )
        self.assertNotEqual(
            checkpoint["recorded_git_state"]["head"],
            checkpoint["current_git_state"]["head"],
        )
        self.assertFalse(checkpoint["git_state_matches"])

    def test_continue_reports_missing_and_malformed_checkpoints(self) -> None:
        self.assertEqual(self.start(), 0)
        result, report = self.continue_feature()
        self.assertEqual(result, 0)
        self.assertIsNone(report["latest_checkpoint"])

        checkpoint_directory = storage(self.repo, self.feature) / "checkpoints"
        checkpoint_directory.mkdir(parents=True)
        (checkpoint_directory / "broken.json").write_text(
            json.dumps({"schema": 1}), encoding="utf-8"
        )
        error = io.StringIO()
        with redirect_stderr(error):
            result, report = self.continue_feature()
        self.assertEqual(result, 2)
        self.assertEqual(report, {})
        self.assertIn("Invalid checkpoint record", error.getvalue())

    def test_interrupted_checkpoint_write_preserves_prior_record(self) -> None:
        self.assertEqual(self.start(), 0)
        result, first = self.checkpoint(completed=("Prior checkpoint",))
        self.assertEqual(result, 0)
        checkpoint_directory = storage(self.repo, self.feature) / "checkpoints"
        first_path = checkpoint_directory / f"{first['checkpoint_id']}.json"
        first_contents = first_path.read_bytes()

        with patch("eng_lifecycle.evidence.os.replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.checkpoint(completed=("Interrupted checkpoint",))

        self.assertEqual(first_path.read_bytes(), first_contents)
        self.assertEqual(
            [path.name for path in checkpoint_directory.iterdir()],
            [first_path.name],
        )
        result, continued = self.continue_feature()
        self.assertEqual(result, 0)
        self.assertEqual(
            continued["latest_checkpoint"]["checkpoint_id"],
            first["checkpoint_id"],
        )

    def test_checkpoint_does_not_modify_readiness_or_approval_evidence(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        self.assertEqual(self.approve(criteria), 0)
        feature_directory = storage(self.repo, self.feature)
        evidence_paths = [
            feature_directory / name
            for name in (
                "evidence.json",
                "review.json",
                "architecture-review.json",
                "approval.json",
                "integration-evidence.json",
                "post-integration.json",
            )
        ]
        for path in evidence_paths[-2:]:
            path.write_text(json.dumps({"sentinel": path.name}), encoding="utf-8")
        before = {path: path.read_bytes() for path in evidence_paths}

        result, _ = self.checkpoint(
            completed=("Record a post-readiness implementation note",)
        )
        self.assertEqual(result, 0)
        self.assertEqual({path: path.read_bytes() for path in evidence_paths}, before)
        output = io.StringIO()
        with redirect_stdout(output):
            status = main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            )
        self.assertEqual(status, 0)

    def test_focused_verification_records_success_and_preserves_receipt_history(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)

        first_status, first_output = self.focused_verify()
        second_status, second_output = self.focused_verify()

        self.assertEqual((first_status, second_status), (0, 0))
        first_path = Path(first_output["receipt_path"])
        second_path = Path(second_output["receipt_path"])
        self.assertTrue(first_path.is_file())
        self.assertTrue(second_path.is_file())
        self.assertNotEqual(first_output["receipt_id"], second_output["receipt_id"])
        self.assertEqual(len(list(first_path.parent.glob("*.json"))), 2)

        receipt = json.loads(first_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["feature"], self.feature)
        self.assertEqual(receipt["outcome"], "passed")
        self.assertEqual(receipt["exit_code"], 0)
        self.assertFalse(receipt["git_state_changed"])
        self.assertEqual(receipt["git_state_before"], receipt["git_state_after"])
        self.assertEqual(
            receipt["content_fingerprint_before"],
            receipt["content_fingerprint_after"],
        )
        self.assertFalse(receipt["content_fingerprint_changed"])
        self.assertEqual(receipt["content_fingerprint_before"]["algorithm"], "sha256")
        self.assertTrue(receipt["started_at"])
        self.assertTrue(receipt["ended_at"])
        self.assertGreaterEqual(receipt["duration_seconds"], 0)
        command = receipt["commands"][0]
        self.assertEqual(command["argv"], ["python3", "-c", "print('focused output')"])
        self.assertEqual(command["outcome"], "passed")
        self.assertEqual(command["exit_code"], 0)
        self.assertEqual(command["stdout"], "focused output\n")
        self.assertRegex(command["output_sha256"], r"^[0-9a-f]{64}$")
        self.assertGreaterEqual(command["duration_seconds"], 0)

    def test_focused_verification_distinguishes_failure_and_execution_error(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        self.set_focused_commands(
            ["python3", "-c", "raise SystemExit(127)"],
            ["eng-lifecycle-command-that-does-not-exist"],
        )

        status, output = self.focused_verify()

        self.assertEqual(status, 1)
        receipt = json.loads(Path(output["receipt_path"]).read_text(encoding="utf-8"))
        self.assertEqual(receipt["outcome"], "execution_error")
        failed, execution_error = receipt["commands"]
        self.assertEqual(failed["outcome"], "failed")
        self.assertEqual(failed["exit_code"], 127)
        self.assertIsNone(failed["execution_error"])
        self.assertEqual(execution_error["outcome"], "execution_error")
        self.assertIsNone(execution_error["exit_code"])
        self.assertTrue(execution_error["execution_error"])
        self.assertNotEqual(
            failed["execution_error"], execution_error["execution_error"]
        )

    def test_focused_verification_flags_git_state_changed_during_execution(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        self.set_focused_commands(
            [
                "python3",
                "-c",
                "from pathlib import Path; Path('verification-output.txt').write_text('changed')",
            ]
        )

        status, output = self.focused_verify()

        self.assertEqual(status, 1)
        receipt = json.loads(Path(output["receipt_path"]).read_text(encoding="utf-8"))
        self.assertEqual(receipt["outcome"], "git_state_changed")
        self.assertTrue(receipt["git_state_changed"])
        self.assertTrue(receipt["content_fingerprint_changed"])
        self.assertEqual(receipt["commands"][0]["outcome"], "passed")
        self.assertNotEqual(receipt["git_state_before"], receipt["git_state_after"])
        self.assertEqual(
            set(receipt["git_state_after"]["changed_paths"])
            - set(receipt["git_state_before"]["changed_paths"]),
            {"verification-output.txt"},
        )

    def test_focused_verification_detects_dirty_file_content_change_with_same_git_state(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        tracked_path = self.repo / "README.md"
        tracked_path.write_text("dirty before verification\n", encoding="utf-8")
        self.set_focused_commands(
            [
                "python3",
                "-c",
                "from pathlib import Path; Path('README.md').write_text('dirty after verification\\n')",
            ]
        )
        status_before = run(
            "git", "status", "--porcelain=v1", "--untracked-files=all", cwd=self.repo
        ).stdout

        status, output = self.focused_verify()

        status_after = run(
            "git", "status", "--porcelain=v1", "--untracked-files=all", cwd=self.repo
        ).stdout
        self.assertEqual(status, 1)
        receipt = json.loads(Path(output["receipt_path"]).read_text(encoding="utf-8"))
        self.assertEqual(status_before, status_after)
        self.assertEqual(receipt["git_state_before"], receipt["git_state_after"])
        self.assertFalse(receipt["git_state_changed"])
        self.assertTrue(receipt["content_fingerprint_changed"])
        self.assertEqual(receipt["outcome"], "input_content_changed")

    def test_focused_verification_detects_configured_ignored_input_change(self) -> None:
        self.assertEqual(self.start(), 0)
        ignored_path = self.repo / "ignored-verification-input.txt"
        exclude_path = self.repo / ".git" / "info" / "exclude"
        exclude_path.write_text(
            exclude_path.read_text(encoding="utf-8")
            + "\n/ignored-verification-input.txt\n",
            encoding="utf-8",
        )
        ignored_path.write_text("before\n", encoding="utf-8")
        self.assertEqual(
            run(
                "git",
                "check-ignore",
                "--quiet",
                str(ignored_path),
                cwd=self.repo,
                check=False,
            ).returncode,
            0,
        )
        self.set_focused_ignored_inputs("ignored-verification-input.txt")
        self.set_focused_commands(
            [
                "python3",
                "-c",
                "from pathlib import Path; Path('ignored-verification-input.txt').write_text('after\\n')",
            ]
        )

        status, output = self.focused_verify()

        receipt = json.loads(Path(output["receipt_path"]).read_text(encoding="utf-8"))
        self.assertEqual(status, 1)
        self.assertEqual(receipt["git_state_before"], receipt["git_state_after"])
        self.assertFalse(receipt["git_state_changed"])
        self.assertTrue(receipt["content_fingerprint_changed"])
        self.assertEqual(receipt["outcome"], "input_content_changed")
        self.assertEqual(
            receipt["content_fingerprint_scope"]["explicit_ignored_inputs"],
            ["ignored-verification-input.txt"],
        )

    def test_focused_verification_fails_closed_when_input_fingerprint_fails(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        self.set_focused_ignored_inputs("missing-verification-input.txt")
        self.set_focused_commands(
            [
                "python3",
                "-c",
                "from pathlib import Path; Path('verification-command-ran.txt').write_text('ran')",
            ]
        )

        status, output = self.focused_verify()

        self.assertEqual(status, 2)
        receipt = json.loads(Path(output["receipt_path"]).read_text(encoding="utf-8"))
        self.assertEqual(receipt["outcome"], "input_fingerprint_error")
        self.assertIsNone(receipt["content_fingerprint_before"])
        self.assertIsNone(receipt["content_fingerprint_after"])
        self.assertIsNone(receipt["content_fingerprint_changed"])
        self.assertIn(
            "missing-verification-input.txt", receipt["content_fingerprint_error"]
        )
        self.assertEqual(receipt["commands"], [])
        self.assertFalse((self.repo / "verification-command-ran.txt").exists())

    def test_focused_verification_receipts_are_isolated_by_feature(self) -> None:
        self.assertEqual(self.start(), 0)
        first_status, first_output = self.focused_verify()
        self.assertEqual(first_status, 0)

        other_feature = "feature/other"
        run("git", "switch", "-c", other_feature, cwd=self.repo)
        other_status, other_output = self.focused_verify(other_feature)

        self.assertEqual(other_status, 0)
        first_path = Path(first_output["receipt_path"])
        other_path = Path(other_output["receipt_path"])
        self.assertNotEqual(first_path.parent, other_path.parent)
        self.assertEqual(len(list(first_path.parent.glob("*.json"))), 1)
        self.assertEqual(len(list(other_path.parent.glob("*.json"))), 1)
        self.assertEqual(
            json.loads(other_path.read_text(encoding="utf-8"))["feature"],
            other_feature,
        )

    def test_focused_verification_persistence_failure_preserves_prior_receipt(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        first_status, first_output = self.focused_verify()
        self.assertEqual(first_status, 0)
        receipt_directory = Path(first_output["receipt_path"]).parent
        first_path = Path(first_output["receipt_path"])
        first_contents = first_path.read_bytes()

        error = io.StringIO()
        with patch(
            "eng_lifecycle.evidence.os.replace", side_effect=OSError("disk full")
        ):
            with redirect_stderr(error):
                status, output = self.focused_verify()

        self.assertEqual(status, 2)
        self.assertEqual(output, {})
        self.assertIn("disk full", error.getvalue())
        self.assertEqual(first_path.read_bytes(), first_contents)
        self.assertEqual(list(receipt_directory.glob("*.json")), [first_path])
        self.assertEqual(list(receipt_directory.glob(".lifecycle-*")), [])

    def test_focused_verification_does_not_modify_formal_lifecycle_evidence(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        self.assertEqual(self.approve(criteria), 0)
        feature_directory = storage(self.repo, self.feature)
        evidence_paths = [
            feature_directory / name
            for name in (
                "commit.json",
                "evidence.json",
                "review.json",
                "architecture-review.json",
                "approval.json",
                "integration-evidence.json",
                "post-integration.json",
            )
        ]
        for path in evidence_paths[-2:]:
            path.write_text(json.dumps({"sentinel": path.name}), encoding="utf-8")
        before = {path: path.read_bytes() for path in evidence_paths}

        status, output = self.focused_verify()

        self.assertEqual(status, 0)
        self.assertTrue(Path(output["receipt_path"]).is_file())
        self.assertEqual({path: path.read_bytes() for path in evidence_paths}, before)

    def test_focused_verification_requires_configuration(self) -> None:
        self.assertEqual(self.start(), 0)
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        del config["focused_verification_gate"]
        config_path.write_text(json.dumps(config), encoding="utf-8")

        error = io.StringIO()
        with redirect_stderr(error):
            status, output = self.focused_verify()

        self.assertEqual(status, 2)
        self.assertEqual(output, {})
        self.assertIn("not configured", error.getvalue())

    def test_continue_requires_the_existing_current_feature_branch(self) -> None:
        self.assertEqual(self.start(), 0)
        run("git", "switch", "develop", cwd=self.repo)
        self.assertEqual(
            main(
                [
                    "continue",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                ]
            ),
            2,
        )

    def test_approval_requires_candidate_bound_architectural_review(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(
            main(
                [
                    "approve",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                    "--message",
                    "APPROVED",
                ]
            ),
            2,
        )
        self.assertFalse(
            list((git_dir(self.repo) / "engineering-lifecycle").rglob("approval.json"))
        )

    def test_changes_requested_architectural_review_blocks_approval(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(
            main(
                [
                    "architecture-review",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                    "--decision",
                    "changes-requested",
                    "--reviewer",
                    "Lifecycle Test",
                    "--evidence",
                    "The candidate requires a follow-up change.",
                ]
            ),
            0,
        )
        self.assertEqual(
            main(
                [
                    "approve",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                    "--message",
                    "APPROVED",
                ]
            ),
            2,
        )

    def test_architectural_review_is_stale_after_candidate_change(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(
            main(
                [
                    "architecture-review",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                    "--decision",
                    "accepted",
                    "--reviewer",
                    "Lifecycle Test",
                    "--evidence",
                    "Reviewed the first candidate.",
                ]
            ),
            0,
        )
        (self.repo / "feature.txt").write_text("revised\n", encoding="utf-8")
        run("git", "add", "feature.txt", cwd=self.repo)
        run("git", "commit", "-m", "Revise candidate", cwd=self.repo)
        self.assertEqual(self.review()[0], 0)
        self.assertEqual(
            main(
                [
                    "approve",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                    "--message",
                    "APPROVED",
                ]
            ),
            2,
        )

    def test_tampered_architectural_review_invalidates_approval(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(self.approve(criteria), 0)
        architecture_review = (
            storage(self.repo, self.feature) / "architecture-review.json"
        )
        record = json.loads(architecture_review.read_text(encoding="utf-8"))
        record["evidence"] = "Changed after approval."
        architecture_review.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(
            main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            ),
            1,
        )

    def test_normal_operation(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        self.assertEqual(self.approve(criteria), 0)
        status = main(
            [
                "status",
                "--repo",
                str(self.repo),
                "--feature",
                self.feature,
                "--criteria-file",
                str(criteria),
            ]
        )
        self.assertEqual(status, 0)

    def test_missing_configuration(self) -> None:
        (self.repo / ".github" / "lifecycle.json").unlink()
        result = main(
            [
                "status",
                "--repo",
                str(self.repo),
                "--feature",
                "x",
                "--criteria",
                "check",
            ]
        )
        self.assertEqual(result, 2)

    def test_runtime_content_fingerprint_detects_file_changes(self) -> None:
        runtime = self.base / "runtime"
        runtime.mkdir()
        executable = runtime / "python"
        executable.write_bytes(b"runtime version one")

        before = runtime_content_fingerprint([executable])
        executable.write_bytes(b"runtime version two")
        after = runtime_content_fingerprint([executable])

        self.assertNotEqual(before["digest"], after["digest"])

    def test_runtime_content_fingerprint_tracks_dangling_symlink_resolution(
        self,
    ) -> None:
        runtime = self.base / "runtime"
        runtime.mkdir()
        link = runtime / "helper"
        link.symlink_to("helper-target")

        before = runtime_content_fingerprint([runtime])
        (runtime / "helper-target").write_text("available", encoding="utf-8")
        after = runtime_content_fingerprint([runtime])

        self.assertNotEqual(before["digest"], after["digest"])

    def test_focused_gate_bootstraps_source_path_without_pythonpath(self) -> None:
        self.assertEqual(self.start(), 0)
        package = self.repo / "src" / "eng_lifecycle"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text('"""Test package."""\n', encoding="utf-8")
        tests = self.repo / "tests"
        tests.mkdir()
        (tests / "test_source_path.py").write_text(
            "import eng_lifecycle\n"
            "import unittest\n"
            "class SourcePathTest(unittest.TestCase):\n"
            "    def test_import(self):\n"
            "        self.assertTrue(eng_lifecycle.__file__)\n",
            encoding="utf-8",
        )
        self.set_focused_commands(
            [
                "python3",
                "-c",
                "import runpy, sys; sys.dont_write_bytecode = True; "
                "sys.path.insert(0, 'src'); "
                "sys.argv = ['unittest', 'discover', '-s', 'tests', "
                "'-p', 'test_source_path.py']; "
                "runpy.run_module('unittest.__main__', run_name='__main__')",
            ]
        )

        with patch.dict(os.environ):
            os.environ.pop("PYTHONPATH", None)
            status, report = self.focused_verify()

        self.assertEqual(status, 0, report)
        self.assertEqual(report["outcome"], "passed")

    def test_readiness_reuse_rejects_secret_environment_inputs(self) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["readiness_gate"]["reuse_context"] = {
            "deterministic": True,
            "inputs": [],
            "environment": ["GITHUB_TOKEN"],
            "python": "python3",
            "distributions": [],
        }
        config_path.write_text(json.dumps(config), encoding="utf-8")

        with self.assertRaisesRegex(LifecycleError, "secret-bearing"):
            load_config(self.repo)

    def test_readiness_reuse_is_disabled_when_git_is_unavailable(self) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["readiness_gate"]["reuse_context"] = {
            "deterministic": True,
            "inputs": [],
            "environment": [],
            "python": "python3",
            "distributions": [],
        }
        config_path.write_text(json.dumps(config), encoding="utf-8")
        original_which = shutil.which

        with patch(
            "eng_lifecycle.cli.shutil.which",
            side_effect=lambda name: None if name == "git" else original_which(name),
        ):
            context = readiness_reuse_context(self.repo, load_config(self.repo))

        self.assertEqual(context, {"reusable": False, "reason": "git-probe-failed"})

    def test_readiness_reuse_is_disabled_for_special_authorization(self) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["readiness_gate"] = {
            "commands": [
                {"argv": ["python3", "-c", "pass"], "authorization": "database"}
            ],
            "reuse_context": {
                "deterministic": True,
                "inputs": [],
                "environment": [],
                "python": "python3",
                "distributions": [],
            },
        }
        config_path.write_text(json.dumps(config), encoding="utf-8")

        context = readiness_reuse_context(self.repo, load_config(self.repo))

        self.assertEqual(
            context,
            {"reusable": False, "reason": "special-authorization"},
        )

    def test_branch_protection_config_binds_base_checks_and_exception(self) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["required_ci"] = ["unit"]
        config["branch_protection"] = {"branches": {"develop": ["unit"], "main": []}}
        config_path.write_text(json.dumps(config), encoding="utf-8")
        loaded = load_config(self.repo)
        self.assertEqual(loaded.protected_branches, {"develop": ["unit"], "main": []})
        self.assertIsNone(loaded.branch_protection_exception)

        config["branch_protection"] = {"exception": "github-free-private"}
        config_path.write_text(json.dumps(config), encoding="utf-8")
        loaded = load_config(self.repo)
        self.assertEqual(loaded.protected_branches, {"develop": ["unit"]})
        self.assertEqual(loaded.branch_protection_exception, "github-free-private")

        config["branch_protection"] = {"branches": {"develop": []}}
        config_path.write_text(json.dumps(config), encoding="utf-8")
        with self.assertRaisesRegex(LifecycleError, "must match required_ci"):
            load_config(self.repo)

    def test_hook_failure_blocks_commit(self) -> None:
        self.assertEqual(self.start(), 0)
        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        hooks = self.repo / ".githooks"
        hooks.mkdir()
        hook = hooks / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        run("git", "config", "core.hooksPath", ".githooks", cwd=self.repo)
        (self.repo / "feature.txt").write_text("feature\n", encoding="utf-8")
        result = main(
            [
                "commit",
                "--repo",
                str(self.repo),
                "--message",
                "Fail hook",
                "--path",
                "feature.txt",
            ]
        )
        self.assertEqual(result, 2)
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)

    def test_candidate_change_invalidates_approval(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(self.approve(criteria), 0)
        (self.repo / "feature.txt").write_text("changed\n", encoding="utf-8")
        run("git", "add", "feature.txt", cwd=self.repo)
        run("git", "commit", "-m", "Change candidate", cwd=self.repo)
        self.assertEqual(
            main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            ),
            1,
        )

    def test_dirty_worktree_invalidates_approval(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(self.approve(criteria), 0)
        (self.repo / "dirty.txt").write_text("dirty\n", encoding="utf-8")
        self.assertEqual(
            main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            ),
            1,
        )

    def test_changed_acceptance_criteria_invalidates_approval(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(self.approve(criteria), 0)
        criteria.write_text("Changed criterion\n", encoding="utf-8")
        self.assertEqual(
            main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            ),
            1,
        )

    def test_changed_quality_policy_invalidates_approval(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(self.approve(criteria), 0)
        self.write_config("python3 -c \"print('changed policy')\"")
        run("git", "add", ".github/lifecycle.json", cwd=self.repo)
        run("git", "commit", "-m", "Change quality policy", cwd=self.repo)
        self.assertEqual(
            main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            ),
            1,
        )

    def change_policy_only(self, criteria: Path) -> None:
        commit = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        tree = run("git", "rev-parse", "HEAD^{tree}", cwd=self.repo).stdout
        criteria_bytes = criteria.read_bytes()
        policy = load_config(self.repo).policy_bytes()
        self.write_config("python3 -c \"print('changed policy')\"")
        self.assertNotEqual(load_config(self.repo).policy_bytes(), policy)
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, commit)
        self.assertEqual(
            run("git", "rev-parse", "HEAD^{tree}", cwd=self.repo).stdout, tree
        )
        self.assertEqual(criteria.read_bytes(), criteria_bytes)

    def test_policy_only_drift_blocks_approval_of_existing_readiness(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        directory = storage(self.repo, self.feature)
        evidence = (directory / "evidence.json").read_bytes()
        review = (directory / "review.json").read_bytes()
        self.change_policy_only(criteria)
        error = io.StringIO()
        with redirect_stderr(error):
            self.assertEqual(
                main(
                    [
                        "approve",
                        "--repo",
                        str(self.repo),
                        "--feature",
                        self.feature,
                        "--criteria-file",
                        str(criteria),
                        "--message",
                        "APPROVED",
                    ]
                ),
                2,
            )
        self.assertIn("quality policy changed", error.getvalue())
        self.assertEqual((directory / "evidence.json").read_bytes(), evidence)
        self.assertEqual((directory / "review.json").read_bytes(), review)
        self.assertFalse((directory / "approval.json").exists())

    def test_policy_only_drift_invalidates_existing_approval_status(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        self.assertEqual(self.approve(criteria), 0)
        self.change_policy_only(criteria)
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            )
        self.assertEqual(result, 1)
        status = json.loads(output.getvalue())
        self.assertFalse(status["valid"])
        self.assertIn("quality policy changed", status["reasons"][0])

    def test_dirty_worktree_still_blocks_approval_after_evidence_validation(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        (self.repo / "dirty.txt").write_text("dirty", encoding="utf-8")
        error = io.StringIO()
        with redirect_stderr(error):
            self.assertEqual(self.approve(criteria), 2)
        self.assertIn("worktree is dirty", error.getvalue().lower())
        self.assertFalse(
            list((git_dir(self.repo) / "engineering-lifecycle").rglob("approval.json"))
        )

    def test_policy_drift_is_reported_before_changed_base(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        self.assertEqual(self.approve(criteria), 0)
        commit = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        tree = run("git", "rev-parse", "HEAD^{tree}", cwd=self.repo).stdout
        criteria_bytes = criteria.read_bytes()
        path = self.repo / ".github" / "lifecycle.json"
        policy = json.loads(path.read_text(encoding="utf-8"))
        policy["base"] = "other-base"
        path.write_text(json.dumps(policy), encoding="utf-8")
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, commit)
        self.assertEqual(
            run("git", "rev-parse", "HEAD^{tree}", cwd=self.repo).stdout, tree
        )
        self.assertEqual(criteria.read_bytes(), criteria_bytes)
        error = io.StringIO()
        with redirect_stderr(error):
            self.assertEqual(self.approve(criteria), 2)
        self.assertIn("quality policy changed", error.getvalue())
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            )
        self.assertEqual(result, 1)
        self.assertIn(
            "quality policy changed", json.loads(output.getvalue())["reasons"][0]
        )

    def test_invalid_approval_record_is_rejected(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(self.approve(criteria), 0)
        directory = git_dir(self.repo) / "engineering-lifecycle"
        approval = next(directory.rglob("approval.json"))
        approval.write_text("{not json", encoding="utf-8")
        result = main(
            [
                "status",
                "--repo",
                str(self.repo),
                "--feature",
                self.feature,
                "--criteria-file",
                str(criteria),
            ]
        )
        self.assertEqual(result, 1)

    def test_readiness_failure_is_captured(self) -> None:
        self.write_config('python3 -c "raise SystemExit(7)"')
        run("git", "add", ".github/lifecycle.json", cwd=self.repo)
        run("git", "commit", "-m", "Set failing readiness gate", cwd=self.repo)
        run("git", "push", "origin", "develop", cwd=self.repo)
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, _ = self.review()
        self.assertEqual(result, 1)

    def test_approval_requires_exact_message(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(self.approve(criteria, "approved"), 2)

    def test_worktree_metadata_uses_actual_git_dir(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        worktree = self.base / "linked-worktree"
        run(
            "git",
            "worktree",
            "add",
            "-b",
            "feature/linked",
            str(worktree),
            "develop",
            cwd=self.repo,
        )
        actual = git_dir(worktree)
        common = run(
            "git",
            "rev-parse",
            "--git-common-dir",
            cwd=worktree,
        ).stdout.strip()
        self.assertNotEqual(str(actual), common)
        self.assertTrue(actual.is_dir())
        criteria = self.base / "linked-criteria.txt"
        criteria.write_text("Linked worktree criterion\n", encoding="utf-8")
        common_args = [
            "--repo",
            str(worktree),
            "--feature",
            "linked",
            "--criteria-file",
            str(criteria),
        ]
        workspace_audit(worktree, [worktree])
        self.assertEqual(
            main(
                [
                    "checkpoint",
                    "--repo",
                    str(worktree),
                    "--feature",
                    "linked",
                    "--next-action",
                    "Review the linked worktree",
                ]
            ),
            0,
        )
        self.assertEqual(main(["review", *common_args]), 0)
        self.assertEqual(
            main(
                [
                    "architecture-review",
                    *common_args,
                    "--decision",
                    "accepted",
                    "--reviewer",
                    "Lifecycle Test",
                    "--evidence",
                    "Reviewed the linked-worktree candidate.",
                ]
            ),
            0,
        )
        self.assertEqual(main(["approve", *common_args, "--message", "APPROVED"]), 0)
        self.assertEqual(main(["status", *common_args]), 0)
        self.assertTrue(list((actual / "engineering-lifecycle").rglob("approval.json")))

    def test_scoped_commit_rejects_existing_staged_changes(self) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "unrelated.txt").write_text("unrelated", encoding="utf-8")
        run("git", "add", "unrelated.txt", cwd=self.repo)
        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        index = run("git", "write-tree", cwd=self.repo).stdout
        self.assertEqual(self.commit(), 2)
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        self.assertEqual(run("git", "write-tree", cwd=self.repo).stdout, index)

    def test_formatting_runs_before_staging_and_is_recorded(self) -> None:
        self.assertEqual(self.start(), 0)
        source = self.repo / "feature.py"
        source.write_text("value=1\n", encoding="utf-8")
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["formatting_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "from pathlib import Path; import sys; "
                    "Path(sys.argv[1]).write_text('value = 1\\n')",
                ]
            ]
        }
        config["commit_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "from pathlib import Path; "
                    "assert Path('feature.py').read_text() == 'value = 1\\n'",
                ]
            ]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )

        output = io.StringIO()
        with redirect_stdout(output):
            result = self.commit_paths("feature.py", ".github/lifecycle.json")

        self.assertEqual(result, 0)
        self.assertEqual(
            run("git", "show", "HEAD:feature.py", cwd=self.repo).stdout,
            "value = 1\n",
        )
        command_output = json.loads(output.getvalue())
        self.assertEqual(command_output["formatting_gate"][0]["exit_code"], 0)
        self.assertEqual(command_output["commit_gate"][0]["exit_code"], 0)
        record = json.loads(
            (storage(self.repo, self.feature) / "commit.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(record["formatting_gate"][0]["exit_code"], 0)
        self.assertEqual(record["commit_gate"][0]["exit_code"], 0)

    def test_formatting_uses_candidate_policy_before_worktree_policy(self) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["formatting_gate"] = {
            "commands": [["python3", "-c", "print('candidate formatter')"]]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )
        run("git", "add", ".github/lifecycle.json", cwd=self.repo)
        run("git", "commit", "-m", "Configure candidate formatter", cwd=self.repo)
        run("git", "push", "origin", "develop", cwd=self.repo)
        self.assertEqual(self.start(), 0)

        config["formatting_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "from pathlib import Path; "
                    "Path('worktree-formatter-ran').touch(); "
                    "print('worktree formatter')",
                ]
            ]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )
        (self.repo / "feature.py").write_text("candidate\n", encoding="utf-8")
        checkpoint_result, _ = self.checkpoint(
            path_dispositions=(
                {
                    "worktree": str(self.repo.resolve()),
                    "path": ".github/lifecycle.json",
                    "task": "test-feature",
                    "disposition": "preserve",
                    "reason": "Preserve worktree-only formatting policy",
                },
            )
        )
        self.assertEqual(checkpoint_result, 0)

        output = io.StringIO()
        with redirect_stdout(output):
            result = main(
                [
                    "commit",
                    "--repo",
                    str(self.repo),
                    "--message",
                    "Add feature",
                    "--path",
                    "feature.py",
                ]
            )

        self.assertEqual(result, 0)
        record = json.loads(output.getvalue())
        self.assertIn("candidate formatter", record["formatting_gate"][0]["stdout"])
        self.assertFalse((self.repo / "worktree-formatter-ran").exists())
        self.assertEqual(
            run("git", "show", "HEAD:.github/lifecycle.json", cwd=self.repo).stdout,
            run(
                "git",
                "show",
                "origin/develop:.github/lifecycle.json",
                cwd=self.repo,
            ).stdout,
        )

    def test_formatter_rejects_symlinked_requested_ancestor(self) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["formatting_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "from pathlib import Path; import sys; "
                    "Path(sys.argv[1]).write_text('modified\\n'); "
                    "Path('formatter-ran').touch()",
                ]
            ]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )
        run("git", "add", ".github/lifecycle.json", cwd=self.repo)
        run("git", "commit", "-m", "Configure symlink formatter", cwd=self.repo)
        run("git", "push", "origin", "develop", cwd=self.repo)
        self.assertEqual(self.start(), 0)

        outside = self.base / "outside"
        outside.mkdir()
        victim = outside / "victim.py"
        victim.write_text("unchanged\n", encoding="utf-8")
        (self.repo / "linked").symlink_to(outside, target_is_directory=True)
        checkpoint_result, _ = self.checkpoint(
            path_dispositions=(
                {
                    "worktree": str(self.repo.resolve()),
                    "path": "linked",
                    "task": "test-feature",
                    "disposition": "include",
                    "reason": "Exercise symlinked formatter scope rejection",
                },
            )
        )
        self.assertEqual(checkpoint_result, 0)

        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        error = io.StringIO()
        with redirect_stderr(error):
            result = main(
                [
                    "commit",
                    "--repo",
                    str(self.repo),
                    "--message",
                    "Add feature",
                    "--path",
                    "linked/victim.py",
                ]
            )

        self.assertEqual(result, 2)
        self.assertIn("symbolic link", error.getvalue())
        self.assertFalse((self.repo / "formatter-ran").exists())
        self.assertEqual(victim.read_text(encoding="utf-8"), "unchanged\n")
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        self.assertEqual(
            run(
                "git", "diff", "--cached", "--quiet", check=False, cwd=self.repo
            ).returncode,
            0,
        )

    def test_failed_worktree_cleanup_preserves_recovery_path(self) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "feature.py").write_text("candidate\n", encoding="utf-8")
        checkpoint_result, _ = self.checkpoint()
        self.assertEqual(checkpoint_result, 0)
        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout

        original_run_git = run_git

        def fail_worktree_remove(root: Path, arguments: list[str], **kwargs):
            if arguments[:2] == ["worktree", "remove"]:
                raise GitError("injected cleanup failure")
            return original_run_git(root, arguments, **kwargs)

        error = io.StringIO()
        with patch("eng_lifecycle.cli.run_git", side_effect=fail_worktree_remove):
            with redirect_stderr(error):
                result = main(
                    [
                        "commit",
                        "--repo",
                        str(self.repo),
                        "--message",
                        "Add feature",
                        "--path",
                        "feature.py",
                    ]
                )

        self.assertEqual(result, 2)
        self.assertIn("injected cleanup failure", error.getvalue())
        self.assertIn("Recover with", error.getvalue())
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        self.assertEqual(
            run(
                "git", "diff", "--cached", "--quiet", check=False, cwd=self.repo
            ).returncode,
            0,
        )
        self.assertEqual(
            (self.repo / "feature.py").read_text(encoding="utf-8"), "candidate\n"
        )
        self.assertFalse((storage(self.repo, self.feature) / "commit.json").exists())
        recovery_path = Path(
            error.getvalue().split("preserved at ", 1)[1].split(".", 1)[0]
        )
        self.assertTrue(recovery_path.is_dir())
        self.assertIn(
            str(recovery_path),
            run("git", "worktree", "list", "--porcelain", cwd=self.repo).stdout,
        )
        original_run_git(
            self.repo,
            ["worktree", "remove", "--force", str(recovery_path)],
        )
        shutil.rmtree(recovery_path.parent)
        self.assertEqual(self.commit_paths("feature.py"), 0)
        self.assertEqual(
            run("git", "show", "HEAD:feature.py", cwd=self.repo).stdout,
            "candidate\n",
        )

    def test_formatting_failure_stops_before_staging_and_commit_checks(self) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "feature.py").write_text("value=1\n", encoding="utf-8")
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["formatting_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "print('formatter failed'); raise SystemExit(4)",
                ]
            ]
        }
        config["commit_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "from pathlib import Path; Path('commit-gate-ran').touch()",
                ]
            ]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )

        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        error = io.StringIO()
        with redirect_stderr(error):
            result = self.commit_paths("feature.py", ".github/lifecycle.json")

        self.assertEqual(result, 2)
        self.assertIn('"failed_gate": "formatting_gate"', error.getvalue())
        self.assertIn("formatter failed", error.getvalue())
        self.assertIn("candidate_created", error.getvalue())
        self.assertFalse((self.repo / "commit-gate-ran").exists())
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        self.assertEqual(
            run(
                "git", "diff", "--cached", "--quiet", check=False, cwd=self.repo
            ).returncode,
            0,
        )

    def test_commit_gate_stops_at_first_failure_and_reports_command(self) -> None:
        self.assertEqual(self.start(), 0)
        source = self.repo / "feature.py"
        source.write_text("value = 1\n", encoding="utf-8")
        readme = self.repo / "README.md"
        readme.write_text("uncommitted README\n", encoding="utf-8")
        unrelated = self.repo / "unrelated.py"
        unrelated.write_text("untracked file\n", encoding="utf-8")
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["commit_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "print('verification failed'); raise SystemExit(5)",
                ],
                [
                    "python3",
                    "-c",
                    "print('later verification ran')",
                ],
            ]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )

        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        checkpoint_result, _ = self.checkpoint(
            path_dispositions=(
                {
                    "worktree": str(self.repo.resolve()),
                    "path": "README.md",
                    "task": "test-feature",
                    "disposition": "preserve",
                    "reason": "Preserve unrelated tracked work",
                },
                {
                    "worktree": str(self.repo.resolve()),
                    "path": "unrelated.py",
                    "task": "test-feature",
                    "disposition": "preserve",
                    "reason": "Preserve unrelated untracked work",
                },
            )
        )
        self.assertEqual(checkpoint_result, 0)
        error = io.StringIO()
        with redirect_stderr(error):
            result = main(
                [
                    "commit",
                    "--repo",
                    str(self.repo),
                    "--message",
                    "Add feature",
                    "--path",
                    "feature.py",
                    "--path",
                    ".github/lifecycle.json",
                ]
            )

        self.assertEqual(result, 2)
        self.assertIn('"failed_gate": "commit_gate"', error.getvalue())
        self.assertIn("verification failed", error.getvalue())
        self.assertIn("python3", error.getvalue())
        self.assertNotIn("later verification ran", error.getvalue())
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        self.assertEqual(readme.read_text(encoding="utf-8"), "uncommitted README\n")
        self.assertEqual(unrelated.read_text(encoding="utf-8"), "untracked file\n")
        self.assertEqual(
            run("git", "show", ":README.md", cwd=self.repo).stdout, "initial\n"
        )
        self.assertEqual(
            run(
                "git", "diff", "--cached", "--quiet", check=False, cwd=self.repo
            ).returncode,
            0,
        )
        self.assertEqual(source.read_text(encoding="utf-8"), "value = 1\n")
        self.assertFalse((storage(self.repo, self.feature) / "commit.json").exists())

    def test_failed_commit_gate_can_be_retried_without_losing_work(self) -> None:
        self.assertEqual(self.start(), 0)
        source = self.repo / "feature.py"
        source.write_text("candidate\n", encoding="utf-8")
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["commit_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "print('first attempt failed'); raise SystemExit(5)",
                ]
            ]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )

        error = io.StringIO()
        with redirect_stderr(error):
            self.assertEqual(
                self.commit_paths("feature.py", ".github/lifecycle.json"), 2
            )
        self.assertIn("first attempt failed", error.getvalue())
        self.assertEqual(source.read_text(encoding="utf-8"), "candidate\n")
        self.assertEqual(
            run(
                "git", "diff", "--cached", "--quiet", check=False, cwd=self.repo
            ).returncode,
            0,
        )

        config["commit_gate"] = {"commands": ["python3 -c \"print('retry passed')\""]}
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(
                self.commit_paths("feature.py", ".github/lifecycle.json"), 0
            )
        self.assertIn("retry passed", output.getvalue())
        self.assertEqual(
            run("git", "show", "HEAD:feature.py", cwd=self.repo).stdout,
            "candidate\n",
        )

    def test_commit_gate_uses_policy_from_candidate_snapshot(self) -> None:
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["commit_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "print('candidate policy failed'); raise SystemExit(4)",
                ]
            ]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )
        run("git", "add", ".github/lifecycle.json", cwd=self.repo)
        run("git", "commit", "-m", "Configure candidate policy", cwd=self.repo)
        run("git", "push", "origin", "develop", cwd=self.repo)
        self.assertEqual(self.start(), 0)

        config["commit_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "print('worktree-only policy passed')",
                ]
            ]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )
        source = self.repo / "feature.py"
        source.write_text("candidate\n", encoding="utf-8")
        checkpoint_result, _ = self.checkpoint(
            path_dispositions=(
                {
                    "worktree": str(self.repo.resolve()),
                    "path": ".github/lifecycle.json",
                    "task": "test-feature",
                    "disposition": "preserve",
                    "reason": "Preserve an unstaged lifecycle policy edit",
                },
            )
        )
        self.assertEqual(checkpoint_result, 0)
        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        error = io.StringIO()
        with redirect_stderr(error):
            result = main(
                [
                    "commit",
                    "--repo",
                    str(self.repo),
                    "--message",
                    "Add feature",
                    "--path",
                    "feature.py",
                ]
            )

        self.assertEqual(result, 2)
        self.assertIn("candidate policy failed", error.getvalue())
        self.assertNotIn("worktree-only policy passed", error.getvalue())
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        self.assertIn(
            "worktree-only policy passed",
            config_path.read_text(encoding="utf-8"),
        )
        self.assertFalse((storage(self.repo, self.feature) / "commit.json").exists())

    def test_commit_gate_verifies_staged_snapshot_and_preserves_unrelated_work(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "feature.py").write_text("candidate\n", encoding="utf-8")
        config_path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["commit_gate"] = {
            "commands": [
                [
                    "python3",
                    "-c",
                    "from pathlib import Path; "
                    "assert Path('feature.py').read_text() == 'candidate\\n'; "
                    "assert Path('README.md').read_text() == 'initial\\n'; "
                    "assert not Path('unrelated.py').exists(); "
                    "Path('verification-ran').touch()",
                ]
            ]
        }
        config_path.write_text(
            json.dumps(config, sort_keys=True, indent=2), encoding="utf-8"
        )
        readme = self.repo / "README.md"
        readme.write_text("uncommitted README\n", encoding="utf-8")
        unrelated = self.repo / "unrelated.py"
        unrelated.write_text("untracked file\n", encoding="utf-8")
        checkpoint_result, _ = self.checkpoint(
            path_dispositions=(
                {
                    "worktree": str(self.repo.resolve()),
                    "path": "README.md",
                    "task": "test-feature",
                    "disposition": "preserve",
                    "reason": "Preserve unrelated tracked work",
                },
                {
                    "worktree": str(self.repo.resolve()),
                    "path": "unrelated.py",
                    "task": "test-feature",
                    "disposition": "preserve",
                    "reason": "Preserve unrelated untracked work",
                },
            )
        )
        self.assertEqual(checkpoint_result, 0)

        output = io.StringIO()
        with redirect_stdout(output):
            result = main(
                [
                    "commit",
                    "--repo",
                    str(self.repo),
                    "--message",
                    "Add feature",
                    "--path",
                    "feature.py",
                    "--path",
                    ".github/lifecycle.json",
                ]
            )

        self.assertEqual(result, 0)
        record = json.loads(output.getvalue())
        self.assertEqual(record["commit_gate"][0]["exit_code"], 0)
        self.assertEqual(
            run("git", "show", "HEAD:feature.py", cwd=self.repo).stdout,
            "candidate\n",
        )
        self.assertEqual(
            run("git", "show", "HEAD:README.md", cwd=self.repo).stdout, "initial\n"
        )
        self.assertEqual(readme.read_text(encoding="utf-8"), "uncommitted README\n")
        self.assertEqual(unrelated.read_text(encoding="utf-8"), "untracked file\n")
        self.assertFalse((self.repo / "verification-ran").exists())
        self.assertEqual(
            run("git", "ls-tree", "HEAD", "unrelated.py", cwd=self.repo).stdout, ""
        )
        worktrees = run("git", "worktree", "list", "--porcelain", cwd=self.repo)
        self.assertEqual(
            sum(line.startswith("worktree ") for line in worktrees.stdout.splitlines()),
            1,
        )

    def test_commit_hook_cannot_change_verified_candidate_snapshot(self) -> None:
        self.assertEqual(self.start(), 0)
        source = self.repo / "feature.py"
        source.write_text("candidate\n", encoding="utf-8")
        hooks = self.repo / ".githooks"
        hooks.mkdir()
        hook = hooks / "pre-commit"
        hook.write_text(
            "#!/bin/sh\nprintf 'hook changed candidate\\n' > feature.py\ngit add feature.py\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)
        run("git", "config", "core.hooksPath", ".githooks", cwd=self.repo)
        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout

        error = io.StringIO()
        with redirect_stderr(error):
            result = self.commit_paths("feature.py")

        self.assertEqual(result, 2)
        self.assertIn(
            "Git commit hooks changed the verified candidate snapshot",
            error.getvalue(),
        )
        self.assertIn('"candidate_created": false', error.getvalue())
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        self.assertEqual(source.read_text(encoding="utf-8"), "candidate\n")
        self.assertEqual(
            run(
                "git", "diff", "--cached", "--quiet", check=False, cwd=self.repo
            ).returncode,
            0,
        )
        self.assertFalse((storage(self.repo, self.feature) / "commit.json").exists())

    def test_scoped_commit_prepares_metadata_from_staged_inputs(self) -> None:
        self.assertEqual(self.start(), 0)
        metadata = self.repo / ".github" / "repository-metadata.json"
        metadata.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "badges": [
                        {
                            "adapter": "python-requires",
                            "source": "pyproject.toml",
                            "output": ".github/badges/python.json",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        manifest = self.repo / "pyproject.toml"
        manifest.write_text('[project]\nrequires-python = ">=3.12"\n', encoding="utf-8")
        args = ["commit", "--repo", str(self.repo), "--message", "Add metadata"]
        self.checkpoint(
            path_dispositions=(
                {
                    "worktree": str(self.repo.resolve()),
                    "path": ".github/badges/python.json",
                    "task": "test-feature",
                    "disposition": "include",
                    "reason": "Generated from the staged repository metadata inputs",
                },
            )
        )
        self.assertEqual(
            main([*args, "--path", ".github", "--path", "pyproject.toml"]), 0
        )
        output = self.repo / ".github/badges/python.json"
        self.assertEqual(
            json.loads(output.read_text(encoding="utf-8"))["message"], ">=3.12"
        )

        manifest.write_text('[project]\nrequires-python = ">=3.13"\n', encoding="utf-8")
        (self.repo / "unrelated.txt").write_text("leave unstaged\n", encoding="utf-8")
        self.checkpoint()
        self.assertEqual(main([*args, "--path", "pyproject.toml"]), 0)
        committed = run(
            "git", "show", "HEAD:.github/badges/python.json", cwd=self.repo
        ).stdout
        self.assertEqual(json.loads(committed)["message"], ">=3.13")
        self.assertIn(
            "?? unrelated.txt", run("git", "status", "--short", cwd=self.repo).stdout
        )

        manifest.write_text('[project]\nrequires-python = ">=3.14"\n', encoding="utf-8")
        (self.repo / "feature.txt").write_text("separate change\n", encoding="utf-8")
        self.checkpoint()
        self.assertEqual(main([*args, "--path", "feature.txt"]), 0)
        committed = run(
            "git", "show", "HEAD:.github/badges/python.json", cwd=self.repo
        ).stdout
        self.assertEqual(json.loads(committed)["message"], ">=3.13")
        self.assertEqual(
            manifest.read_text(encoding="utf-8"),
            '[project]\nrequires-python = ">=3.14"\n',
        )

    def test_metadata_preparation_preserves_conflicting_output(self) -> None:
        self.assertEqual(self.start(), 0)
        metadata = self.repo / ".github" / "repository-metadata.json"
        metadata.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "badges": [
                        {
                            "adapter": "python-requires",
                            "source": "pyproject.toml",
                            "output": ".github/badges/python.json",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        manifest = self.repo / "pyproject.toml"
        manifest.write_text('[project]\nrequires-python = ">=3.12"\n', encoding="utf-8")
        args = ["commit", "--repo", str(self.repo), "--message", "Metadata"]
        self.checkpoint(
            path_dispositions=(
                {
                    "worktree": str(self.repo.resolve()),
                    "path": ".github/badges/python.json",
                    "task": "test-feature",
                    "disposition": "include",
                    "reason": "Generated from the staged repository metadata inputs",
                },
            )
        )
        self.assertEqual(
            main([*args, "--path", ".github", "--path", "pyproject.toml"]), 0
        )
        output = self.repo / ".github/badges/python.json"
        output.write_text("custom change\n", encoding="utf-8")
        manifest.write_text('[project]\nrequires-python = ">=3.13"\n', encoding="utf-8")
        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        self.checkpoint()
        self.assertEqual(main([*args, "--path", "pyproject.toml"]), 2)
        self.assertEqual(output.read_text(encoding="utf-8"), "custom change\n")
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)

    def test_hook_validates_staged_blobs_not_worktree(self) -> None:
        self.assertEqual(self.start(), 0)
        hook = Path(__file__).resolve().parents[1] / ".githooks" / "check-staged.py"
        source = self.repo / "sample.py"
        source.write_text("def broken(:\n", encoding="utf-8")
        run("git", "add", "sample.py", cwd=self.repo)
        source.write_text("value = 1\n", encoding="utf-8")
        self.assertNotEqual(
            run("python3", str(hook), cwd=self.repo, check=False).returncode, 0
        )
        run("git", "add", "sample.py", cwd=self.repo)
        source.write_text("def broken(:\n", encoding="utf-8")
        self.assertEqual(
            run("python3", str(hook), cwd=self.repo, check=False).returncode, 0
        )

    def test_wrong_feature_rejected_for_all_review_commands(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        for command in ("review", "approve", "status"):
            args = [
                command,
                "--repo",
                str(self.repo),
                "--feature",
                "wrong",
                "--criteria-file",
                str(criteria),
            ]
            if command == "approve":
                args += ["--message", "APPROVED"]
            self.assertEqual(main(args), 2)

    def test_empty_and_malformed_required_checks_fail(self) -> None:
        self.assertEqual(self.start(), 0)
        path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        for commands in (
            [],
            [""],
            ["'"],
            [123],
            [{"argv": ["true"], "authorization": "unknown"}],
        ):
            config["readiness_gate"]["commands"] = commands
            path.write_text(json.dumps(config), encoding="utf-8")
            self.assertEqual(
                main(
                    [
                        "review",
                        "--repo",
                        str(self.repo),
                        "--feature",
                        self.feature,
                        "--criteria",
                        "check",
                    ]
                ),
                2,
            )

    def test_authorized_check_is_not_run_without_authorization(self) -> None:
        self.assertEqual(self.start(), 0)
        path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        marker = self.base / "ran"
        config["readiness_gate"]["commands"] = [
            {
                "argv": ["python3", "-c", f"open({str(marker)!r}, 'w').write('ran')"],
                "authorization": "database",
            }
        ]
        path.write_text(json.dumps(config), encoding="utf-8")
        run("git", "add", ".github/lifecycle.json", cwd=self.repo)
        run("git", "commit", "-m", "Configure authorized check", cwd=self.repo)
        self.checkpoint()
        args = [
            "review",
            "--repo",
            str(self.repo),
            "--feature",
            self.feature,
            "--criteria",
            "check",
        ]
        self.assertEqual(main(args), 1)
        self.assertFalse(marker.exists())
        self.assertEqual(
            main(
                [
                    "approve",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria",
                    "check",
                    "--message",
                    "APPROVED",
                ]
            ),
            2,
        )
        self.assertEqual(main([*args, "--authorize", "database"]), 0)
        self.assertTrue(marker.exists())

    def test_interrupted_review_invalidates_previous_success(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        self.assertEqual(self.approve(criteria), 0)
        with patch("eng_lifecycle.cli.run_command", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.review()
        status, report = self.continue_feature()
        self.assertEqual(status, 0)
        interrupted = report["unfinished_executions"]
        self.assertEqual(len(interrupted), 1)
        self.assertEqual(interrupted[0]["command"], "review")
        self.assertEqual(
            interrupted[0]["classification"], "interrupted_or_completion_unrecorded"
        )
        self.assertEqual(self.approve(criteria), 2)
        self.assertEqual(
            main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            ),
            1,
        )

    def test_tampered_review_or_evidence_cannot_be_approved(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        directory = storage(self.repo, self.feature)
        evidence_path = directory / "evidence.json"
        review_path = directory / "review.json"
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        evidence["commands"] = []
        evidence_path.write_text(json.dumps(evidence), encoding="utf-8")
        review = json.loads(review_path.read_text(encoding="utf-8"))
        review["evidence_sha256"] = sha256_bytes(evidence_path.read_bytes())
        review_path.write_text(json.dumps(review), encoding="utf-8")
        self.assertEqual(self.approve(criteria), 2)
        self.assertFalse((directory / "approval.json").exists())

    def test_fresh_successful_review_preserves_approval(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        result, criteria = self.review()
        self.assertEqual(result, 0)
        self.assertEqual(self.approve(criteria), 0)
        self.assertEqual(self.review()[0], 0)
        self.assertEqual(
            main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            ),
            0,
        )

    def test_visual_changes_require_a_base_policy_and_cannot_be_skipped(self) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/view.tsx").write_text(
            "export default 1\n", encoding="utf-8"
        )
        self.assertEqual(self.commit_paths("src/ui/view.tsx"), 0)

        result, criteria = self.review()
        self.assertEqual(result, 1)
        evidence = json.loads(
            (storage(self.repo, self.feature) / "evidence.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(evidence["visual_verification"]["status"], "failed")
        self.assertIn(
            "visual_verification_gate",
            evidence["visual_verification"]["error"],
        )
        self.assertEqual(self.approve(criteria), 2)

    def test_svg_assets_require_a_base_policy_and_cannot_be_skipped(self) -> None:
        self.assertEqual(self.start(), 0)
        (self.repo / "public").mkdir()
        (self.repo / "public/logo.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg"></svg>\n',
            encoding="utf-8",
        )
        (self.repo / "public/logo.svgz").write_text(
            "compressed SVG fixture\n",
            encoding="utf-8",
        )
        self.assertEqual(
            self.commit_paths("public/logo.svg", "public/logo.svgz"),
            0,
        )

        result, criteria = self.review()
        self.assertEqual(result, 1)
        evidence = json.loads(
            (storage(self.repo, self.feature) / "evidence.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(evidence["visual_verification"]["status"], "failed")
        self.assertIn(
            "visual_verification_gate",
            evidence["visual_verification"]["error"],
        )
        self.assertIn(
            "public/logo.svgz",
            evidence["visual_verification"]["error"],
        )
        self.assertEqual(self.approve(criteria), 2)

    def test_visual_gate_records_candidate_baseline_configuration_and_scenarios(
        self,
    ) -> None:
        self.configure_visual_gate()
        self.assertEqual(self.start(), 0)
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/view.tsx").write_text(
            "export default 1\n", encoding="utf-8"
        )
        self.assertEqual(self.commit_paths("src/ui/view.tsx"), 0)

        result, _ = self.review()
        evidence = json.loads(
            (storage(self.repo, self.feature) / "evidence.json").read_text(
                encoding="utf-8"
            )
        )
        visual = evidence["visual_verification"]
        self.assertEqual(result, 0, visual)
        self.assertEqual(visual["status"], "passed")
        self.assertEqual(visual["candidate_commit"], evidence["candidate_commit"])
        self.assertEqual(
            visual["baseline"]["source_commit"],
            run("git", "rev-parse", "develop", cwd=self.repo).stdout.strip(),
        )
        self.assertRegex(visual["baseline"]["manifest_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(visual["verification_config_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(visual["report"]["scenarios"][0]["route"], "/")
        self.assertEqual(visual["report"]["scenarios"][0]["identity"], "guest")
        self.assertEqual(visual["command"]["exit_code"], 0)
        self.assertGreaterEqual(visual["command"]["duration_seconds"], 0)

    def test_approved_visual_evidence_remains_bound_after_candidate_merge(self) -> None:
        self.configure_visual_gate()
        self.assertEqual(self.start(), 0)
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/view.tsx").write_text(
            "export default 1\n", encoding="utf-8"
        )
        self.assertEqual(self.commit_paths("src/ui/view.tsx"), 0)

        result, criteria = self.review()
        self.assertEqual(result, 0)
        evidence = json.loads(
            (storage(self.repo, self.feature) / "evidence.json").read_text(
                encoding="utf-8"
            )
        )
        candidate = evidence["candidate_commit"]
        self.assertEqual(self.approve(criteria), 0)

        run("git", "switch", "develop", cwd=self.repo)
        run(
            "git",
            "merge",
            "--no-ff",
            self.feature,
            "-m",
            "Merge approved visual candidate",
            cwd=self.repo,
        )

        approved = approved_candidate(
            self.repo,
            load_config(self.repo),
            self.feature,
            SimpleNamespace(criteria_file=str(criteria), criteria=None),
        )
        self.assertEqual(approved[0], candidate)

    def test_candidate_cannot_remove_base_visual_policy_to_skip_gate(self) -> None:
        self.configure_visual_gate()
        self.assertEqual(self.start(), 0)
        lifecycle_path = self.repo / ".github/lifecycle.json"
        lifecycle = json.loads(lifecycle_path.read_text(encoding="utf-8"))
        lifecycle.pop("visual_verification_gate")
        lifecycle_path.write_text(
            json.dumps(lifecycle, sort_keys=True, indent=2), encoding="utf-8"
        )
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/view.tsx").write_text(
            "export default 1\n", encoding="utf-8"
        )
        self.assertEqual(
            self.commit_paths(".github/lifecycle.json", "src/ui/view.tsx"),
            0,
        )

        result, criteria = self.review()
        self.assertEqual(result, 0)
        evidence = json.loads(
            (storage(self.repo, self.feature) / "evidence.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(evidence["visual_verification"]["status"], "passed")
        self.assertEqual(self.approve(criteria), 0)

    def test_failed_visual_or_layout_assertion_cannot_be_approved(self) -> None:
        self.configure_visual_gate(screenshot_passed=False)
        self.assertEqual(self.start(), 0)
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/view.tsx").write_text(
            "export default 1\n", encoding="utf-8"
        )
        self.assertEqual(self.commit_paths("src/ui/view.tsx"), 0)

        result, criteria = self.review()
        self.assertEqual(result, 1)
        evidence = json.loads(
            (storage(self.repo, self.feature) / "evidence.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(evidence["visual_verification"]["status"], "failed")
        self.assertIn(
            "Visual or layout assertion failed",
            evidence["visual_verification"]["error"],
        )
        self.assertEqual(self.approve(criteria), 2)

    def test_layout_overflow_assertion_cannot_be_approved(self) -> None:
        self.configure_visual_gate(layout_passed=False)
        self.assertEqual(self.start(), 0)
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/view.tsx").write_text(
            "export default 1\n", encoding="utf-8"
        )
        self.assertEqual(self.commit_paths("src/ui/view.tsx"), 0)

        result, criteria = self.review()
        self.assertEqual(result, 1)
        evidence = json.loads(
            (storage(self.repo, self.feature) / "evidence.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(evidence["visual_verification"]["status"], "failed")
        self.assertIn(
            "Visual or layout assertion failed",
            evidence["visual_verification"]["error"],
        )
        self.assertEqual(self.approve(criteria), 2)

    def test_ui_change_cannot_be_combined_with_visual_baseline_update(self) -> None:
        self.configure_visual_gate()
        self.assertEqual(self.start(), 0)
        (self.repo / "src/ui").mkdir(parents=True)
        (self.repo / "src/ui/view.tsx").write_text(
            "export default 1\n", encoding="utf-8"
        )
        baseline_paths = self.update_visual_baseline()
        self.assertEqual(
            self.commit_paths("src/ui/view.tsx", *baseline_paths),
            0,
        )

        result, criteria = self.review()
        self.assertEqual(result, 1)
        evidence = json.loads(
            (storage(self.repo, self.feature) / "evidence.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(evidence["visual_verification"]["status"], "failed")
        self.assertIn(
            "may not change visual baselines and UI paths together",
            evidence["visual_verification"]["error"],
        )
        self.assertEqual(self.approve(criteria), 2)

    def test_baseline_only_update_is_versioned_and_bound_to_owner_approval(
        self,
    ) -> None:
        self.configure_visual_gate()
        self.assertEqual(self.start(), 0)
        baseline_paths = self.update_visual_baseline()
        self.assertEqual(self.commit_paths(*baseline_paths), 0)

        result, criteria = self.review()
        self.assertEqual(result, 0)
        evidence_path = storage(self.repo, self.feature) / "evidence.json"
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        visual = evidence["visual_verification"]
        self.assertEqual(visual["status"], "baseline_update")
        self.assertEqual(visual["baseline"]["version"], "2026.2")
        self.assertNotIn("command", visual)
        self.assertEqual(self.approve(criteria), 0)
        approval = json.loads(
            (storage(self.repo, self.feature) / "approval.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            approval["visual_baseline_update"],
            {
                "candidate_commit": evidence["candidate_commit"],
                "version": "2026.2",
                "manifest_sha256": visual["baseline"]["manifest_sha256"],
                "evidence_sha256": sha256_bytes(evidence_path.read_bytes()),
            },
        )
        approval["visual_baseline_update"]["manifest_sha256"] = "0" * 64
        approval_path = storage(self.repo, self.feature) / "approval.json"
        approval_path.write_text(json.dumps(approval), encoding="utf-8")
        with self.assertRaises(LifecycleError):
            approved_candidate(
                self.repo,
                load_config(self.repo),
                self.feature,
                SimpleNamespace(criteria_file=str(criteria), criteria=None),
            )

    def test_readiness_check_mutating_worktree_fails(self) -> None:
        self.assertEqual(self.start(), 0)
        self.write_config("python3 -c \"open('unexpected', 'w').write('x')\"")
        run("git", "add", ".github/lifecycle.json", cwd=self.repo)
        run("git", "commit", "-m", "Configure mutating check", cwd=self.repo)
        self.assertEqual(self.review()[0], 2)
        self.assertEqual(self.approve(self.base / "acceptance.txt"), 2)

    def test_start_rejects_local_ahead_and_dirty_state(self) -> None:
        (self.repo / "README.md").write_text("ahead\n", encoding="utf-8")
        run("git", "add", "README.md", cwd=self.repo)
        run("git", "commit", "-m", "Local ahead", cwd=self.repo)
        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        self.assertEqual(self.start(), 2)
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        (self.repo / "dirty").write_text("dirty", encoding="utf-8")
        self.assertEqual(self.start(), 2)

    def test_start_generates_and_reuses_clean_disposable_branch(self) -> None:
        self.assertEqual(self.start(), 0)
        branch = self.feature
        self.assertRegex(branch, r"^feature/next-[0-9a-f]{32}$")
        self.assertEqual(
            run("git", "branch", "--show-current", cwd=self.repo).stdout.strip(), branch
        )
        self.assertEqual(
            run(
                "git",
                "ls-remote",
                "--heads",
                "origin",
                f"refs/heads/{branch}",
                cwd=self.repo,
            ).stdout,
            "",
        )
        self.assertEqual(self.commit(), 0)
        committed = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.feature, branch)
        self.assertEqual(
            run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, committed
        )
        self.assertEqual(
            run(
                "git", "branch", "--list", "feature/next-*", cwd=self.repo
            ).stdout.splitlines(),
            [f"* {branch}"],
        )

    def test_start_retries_local_and_remote_branch_collisions(self) -> None:
        local_id = "a" * 32
        remote_id = "b" * 32
        selected_id = "c" * 32
        local_branch = f"feature/next-{local_id}"
        remote_branch = f"feature/next-{remote_id}"
        run("git", "branch", local_branch, cwd=self.repo)
        local_tip = run("git", "rev-parse", local_branch, cwd=self.repo).stdout
        run(
            "git",
            "push",
            "origin",
            f"develop:refs/heads/{remote_branch}",
            cwd=self.repo,
        )
        remote_tip = run(
            "git",
            "ls-remote",
            "--heads",
            "origin",
            f"refs/heads/{remote_branch}",
            cwd=self.repo,
        ).stdout
        generated = iter((local_id, remote_id, selected_id))
        with patch(
            "eng_lifecycle.cli.uuid.uuid4",
            side_effect=lambda: SimpleNamespace(hex=next(generated)),
        ):
            self.assertEqual(self.start(), 0)
        self.assertEqual(self.feature, f"feature/next-{selected_id}")
        self.assertEqual(
            run("git", "rev-parse", local_branch, cwd=self.repo).stdout, local_tip
        )
        self.assertEqual(
            run(
                "git",
                "ls-remote",
                "--heads",
                "origin",
                f"refs/heads/{remote_branch}",
                cwd=self.repo,
            ).stdout,
            remote_tip,
        )
        self.assertEqual(
            run(
                "git",
                "ls-remote",
                "--heads",
                "origin",
                f"refs/heads/{self.feature}",
                cwd=self.repo,
            ).stdout,
            "",
        )

    def test_start_preserves_dirty_generated_branch_and_rejects_other_branches(
        self,
    ) -> None:
        self.assertEqual(self.start(), 0)
        generated_branch = self.feature
        (self.repo / "uncommitted.txt").write_text("preserve\n", encoding="utf-8")
        self.assertEqual(self.start(), 2)
        self.assertEqual(
            run("git", "branch", "--show-current", cwd=self.repo).stdout.strip(),
            generated_branch,
        )
        self.assertTrue((self.repo / "uncommitted.txt").exists())
        (self.repo / "uncommitted.txt").unlink()

        run("git", "switch", "develop", cwd=self.repo)
        run("git", "switch", "-c", "feature/unrelated", cwd=self.repo)
        self.assertEqual(self.start(), 2)
        self.assertEqual(
            run("git", "branch", "--show-current", cwd=self.repo).stdout.strip(),
            "feature/unrelated",
        )

    def test_start_fast_forwards_remote_ahead(self) -> None:
        other = self.base / "other"
        run("git", "clone", "-b", "develop", str(self.bare), str(other))
        run("git", "config", "user.name", "Lifecycle Test", cwd=other)
        run("git", "config", "user.email", "lifecycle@example.invalid", cwd=other)
        (other / "new").write_text("remote", encoding="utf-8")
        run("git", "add", "new", cwd=other)
        run("git", "commit", "-m", "Remote ahead", cwd=other)
        run("git", "push", "origin", "develop", cwd=other)
        remote = run("git", "rev-parse", "HEAD", cwd=other).stdout
        self.assertEqual(self.start(), 0)
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, remote)

    def test_start_rejects_diverged_and_in_progress_git_state(self) -> None:
        other = self.base / "other"
        run("git", "clone", "-b", "develop", str(self.bare), str(other))
        run("git", "config", "user.name", "Lifecycle Test", cwd=other)
        run("git", "config", "user.email", "lifecycle@example.invalid", cwd=other)
        (other / "remote").write_text("remote", encoding="utf-8")
        run("git", "add", "remote", cwd=other)
        run("git", "commit", "-m", "Remote", cwd=other)
        run("git", "push", "origin", "develop", cwd=other)
        (self.repo / "local").write_text("local", encoding="utf-8")
        run("git", "add", "local", cwd=self.repo)
        run("git", "commit", "-m", "Local", cwd=self.repo)
        before = run("git", "rev-parse", "HEAD", cwd=self.repo).stdout
        self.assertEqual(self.start(), 2)
        self.assertEqual(run("git", "rev-parse", "HEAD", cwd=self.repo).stdout, before)
        (git_dir(self.repo) / "MERGE_HEAD").write_text(before, encoding="utf-8")
        self.assertEqual(self.start(), 2)

    def test_missing_or_mismatched_review_evidence_is_rejected(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        directory = storage(self.repo, self.feature)
        evidence = directory / "evidence.json"
        original = evidence.read_text(encoding="utf-8")
        evidence.unlink()
        self.assertEqual(self.approve(criteria), 2)
        evidence.write_text(original + " ", encoding="utf-8")
        self.assertEqual(self.approve(criteria), 2)
        self.assertFalse((directory / "approval.json").exists())

    def test_semantically_invalid_approval_record_is_rejected(self) -> None:
        self.assertEqual(self.start(), 0)
        self.assertEqual(self.commit(), 0)
        _, criteria = self.review()
        self.assertEqual(self.approve(criteria), 0)
        approval = next(
            (git_dir(self.repo) / "engineering-lifecycle").rglob("approval.json")
        )
        record = json.loads(approval.read_text(encoding="utf-8"))
        record["approved_at"] = ""
        approval.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(
            main(
                [
                    "status",
                    "--repo",
                    str(self.repo),
                    "--feature",
                    self.feature,
                    "--criteria-file",
                    str(criteria),
                ]
            ),
            1,
        )

    def test_verification_entrypoint_propagates_unit_test_failure(self) -> None:
        fixture = self.base / "verification"
        (fixture / "scripts").mkdir(parents=True)
        (fixture / "src").mkdir()
        (fixture / "tests").mkdir()
        script = Path(__file__).resolve().parents[1] / "scripts" / "verify"
        shutil.copy2(script, fixture / "scripts" / "verify")
        (fixture / "tests" / "test_failure.py").write_text(
            "import unittest\n"
            "class Failure(unittest.TestCase):\n"
            "    def test_failure(self):\n"
            "        self.fail('expected failure')\n",
            encoding="utf-8",
        )
        result = run(
            "sh", str(fixture / "scripts" / "verify"), cwd=self.base, check=False
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("expected failure", result.stderr)

    def test_verification_entrypoint_propagates_compile_failure(self) -> None:
        fixture = self.base / "verification"
        (fixture / "scripts").mkdir(parents=True)
        (fixture / "src").mkdir()
        (fixture / "tests").mkdir()
        script = Path(__file__).resolve().parents[1] / "scripts" / "verify"
        shutil.copy2(script, fixture / "scripts" / "verify")
        (fixture / "src" / "broken.py").write_text("def broken(:\n", encoding="utf-8")
        result = run(
            "sh", str(fixture / "scripts" / "verify"), cwd=self.base, check=False
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SyntaxError", result.stdout)


if __name__ == "__main__":
    unittest.main()
