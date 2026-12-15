from __future__ import annotations

import io
import itertools
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from eng_lifecycle.cli import main
from eng_lifecycle.config import LifecycleError
from eng_lifecycle.gitops import git_dir, run_git
from eng_lifecycle.handoff import required_handoff_paths
from eng_lifecycle.integration import (
    integration_lock,
    required_checks,
    run_git as integration_run_git,
)
from eng_lifecycle.workspace import workspace_audit


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


class FakeGitHub:
    def __init__(self, repo: Path, bare: Path, parent: Path) -> None:
        self.repo, self.bare, self.parent = repo, bare, parent
        self.pr: dict[str, object] | None = None
        self.created = 0
        self.merged = 0
        self.merge_error_after_apply = False
        self.unresolved = False
        self.review_commit: str | None = None
        self.review_state: str | None = "APPROVED"
        self.review_author = "reviewer"
        self.branch_protection: dict[str, object] | None = {
            "required_status_checks": {
                "contexts": ["unit"],
                "checks": [{"context": "unit", "app_id": -1}],
            },
            "enforce_admins": {"enabled": True},
            "required_pull_request_reviews": {
                "required_approving_review_count": 0,
                "require_code_owner_reviews": False,
                "require_last_push_approval": False,
                "bypass_pull_request_allowances": {
                    "users": [],
                    "teams": [],
                    "apps": [],
                },
            },
            "required_conversation_resolution": {"enabled": True},
            "allow_force_pushes": {"enabled": False},
            "allow_deletions": {"enabled": False},
        }
        self.active_rules: list[dict[str, object]] = []
        self.rulesets: dict[int, dict[str, object]] = {}
        self.branches = [{"name": "develop"}]
        self.private = False
        self.github_free_restriction = False

    def create_pr(self) -> None:
        self.pr = {
            "number": 7,
            "state": "OPEN",
            "baseRefName": "develop",
            "baseRefOid": git(self.repo, "rev-parse", "develop"),
            "headRefName": "feature/example",
            "headRefOid": git(self.repo, "rev-parse", "HEAD"),
            "isCrossRepository": False,
            "isDraft": False,
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN",
            "mergeCommit": None,
            "reviewDecision": "APPROVED",
            "author": {"login": "contributor"},
            "statusCheckRollup": [self.ci_check()],
            "url": "https://github.com/example/repo/pull/7",
        }

    def ci_check(
        self,
        *,
        status: str = "COMPLETED",
        conclusion: str | None = "SUCCESS",
        run_id: int = 123,
    ) -> dict[str, object]:
        return {
            "name": "unit",
            "status": status,
            "conclusion": conclusion if status == "COMPLETED" else None,
            "databaseId": run_id,
            "workflowName": "Verify",
            "detailsUrl": (
                f"https://github.com/example/repo/actions/runs/{run_id}/job/{run_id + 1}"
            ),
            "startedAt": "2026-12-15T10:00:00Z",
        }

    def json_call(self, root: Path, args: list[str]) -> object:
        if args and args[0] == "api" and args[1] != "graphql":
            endpoint = args[-1]
            if "/branches?" in endpoint:
                return [self.branches]
            if endpoint == "repos/example/repo":
                return {"private": self.private}
            if endpoint.endswith("/protection") and self.github_free_restriction:
                raise LifecycleError(
                    "GitHub command failed: Upgrade to GitHub Pro or make this "
                    "repository public (HTTP 403)"
                )
            if endpoint.endswith("/protection"):
                return self.branch_protection
            if "/rules/branches/" in endpoint:
                return self.active_rules
            if "/rulesets/" in endpoint:
                try:
                    identifier = int(endpoint.rsplit("/", 1)[1])
                except ValueError as error:
                    raise AssertionError(args) from error
                return self.rulesets[identifier]
            raise AssertionError(args)
        if args[:2] == ["pr", "list"]:
            return [] if self.pr is None else [self.pr.copy()]
        if args[:2] == ["pr", "view"]:
            if self.pr is None:
                raise AssertionError("Missing simulated PR")
            return self.pr.copy()
        if args[:2] == ["api", "graphql"]:
            if any("latestOpinionatedReviews" in arg for arg in args):
                assert self.pr is not None
                nodes = [] if self.review_state is None else [{
                    "state": self.review_state,
                    "commit": {"oid": self.review_commit or self.pr["headRefOid"]},
                    "author": {"login": self.review_author},
                }]
                return {
                    "data": {"repository": {"pullRequest": {"latestOpinionatedReviews": {
                        "nodes": nodes,
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                    }}}}
                }
            return {
                "data": {"repository": {"pullRequest": {"reviewThreads": {
                    "nodes": [{"isResolved": not self.unresolved}],
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                }}}}
            }
        raise AssertionError(args)

    def command(self, root: Path, args: list[str]) -> str:
        if args[:2] == ["api", "graphql"]:
            return json.dumps(self.json_call(root, args))
        if args and args[0] == "api":
            return json.dumps(self.json_call(root, args))
        if args[:2] in (["pr", "list"], ["pr", "view"]):
            return json.dumps(self.json_call(root, args))
        if args[:2] == ["pr", "create"]:
            self.created += 1
            self.create_pr()
            return ""
        if args[:2] == ["pr", "merge"]:
            if self.pr is None:
                raise AssertionError("Missing simulated PR")
            self.merged += 1
            clone = self.parent / "merge-clone"
            subprocess.run(
                ["git", "clone", "-b", "develop", str(self.bare), str(clone)],
                check=True, capture_output=True, text=True,
            )
            git(clone, "config", "user.name", "Integration Test")
            git(clone, "config", "user.email", "integration@example.invalid")
            git(clone, "merge", "--no-ff", "origin/feature/example", "-m", "Merge feature")
            git(clone, "push", "origin", "develop")
            if self.merge_error_after_apply:
                self.merge_error_after_apply = False
                raise LifecycleError("GitHub command timed out: pr merge")
            self.pr["state"] = "MERGED"
            self.pr["mergeCommit"] = {"oid": git(clone, "rev-parse", "HEAD")}
            return ""
        raise AssertionError(args)


class IntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.repo = self.base / "repo"
        self.bare = self.base / "origin.git"
        self.repo.mkdir()
        git(self.repo, "init", "-b", "develop")
        git(self.repo, "config", "user.name", "Integration Test")
        git(self.repo, "config", "user.email", "integration@example.invalid")
        (self.repo / ".github").mkdir()
        config = {
            "schema": 1, "base": "develop", "feature_prefix": "feature/",
            "merge_strategy": "merge", "commit_gate": {"commands": []},
            "readiness_gate": {"commands": [["python3", "-c", "pass"]]},
            "integration_gate": {"commands": []}, "required_ci": ["unit"],
            "branch_protection": {"branches": {"develop": ["unit"]}},
            "required_review": True, "special_authorization": ["database"],
        }
        (self.repo / ".github" / "lifecycle.json").write_text(json.dumps(config), encoding="utf-8")
        (self.repo / "README.md").write_text("initial\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "Initial")
        subprocess.run(["git", "init", "--bare", str(self.bare)], check=True, capture_output=True)
        git(self.repo, "remote", "add", "origin", str(self.bare))
        git(self.repo, "push", "-u", "origin", "develop")
        self.criteria = self.base / "criteria.txt"
        self.criteria.write_text("A verified change\n", encoding="utf-8")
        self.args = [
            "--repo", str(self.repo), "--feature", "example", "--criteria-file", str(self.criteria)
        ]
        git(self.repo, "switch", "-c", "feature/example")
        (self.repo / "feature.txt").write_text("feature\n", encoding="utf-8")
        self.checkpoint()
        self.assertEqual(main([
            "commit", "--repo", str(self.repo), "--message", "Feature", "--path", "feature.txt"
        ]), 0)
        self.assertEqual(main(["review", *self.args]), 0)
        self.candidate = git(self.repo, "rev-parse", "HEAD")
        self.fake = FakeGitHub(self.repo, self.bare, self.base)
        self.patchers = [
            patch("eng_lifecycle.integration.origin_repository", return_value=("github.com", "example", "repo")),
            patch("eng_lifecycle.integration.gh", side_effect=self.fake.command),
        ]
        for item in self.patchers:
            item.start()

    def tearDown(self) -> None:
        for item in self.patchers:
            item.stop()
        self.temp.cleanup()

    def approve(self) -> None:
        self.assertEqual(
            main(
                [
                    "architecture-review",
                    *self.args,
                    "--decision",
                    "accepted",
                    "--reviewer",
                    "Integration Test",
                    "--evidence",
                    "Reviewed the candidate architecture and recorded findings.",
                ]
            ),
            0,
        )
        self.assertEqual(main(["approve", *self.args, "--message", "APPROVED"]), 0)

    def checkpoint(self) -> None:
        audit = workspace_audit(self.repo, [self.repo])
        required, _ = required_handoff_paths(self.repo, "develop", audit)
        args = [
            "checkpoint",
            "--repo",
            str(self.repo),
            "--feature",
            "example",
            "--next-action",
            "Continue integration test",
        ]
        for item in required:
            args.extend(
                [
                    "--path-disposition",
                    json.dumps(
                        {
                            **item,
                            "task": "integration-test",
                            "disposition": "include",
                            "reason": "Owned by the integration test fixture",
                        }
                    ),
                ]
            )
        self.assertEqual(main(args), 0)

    def update_policy(self, **changes: object) -> None:
        path = self.repo / ".github" / "lifecycle.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        for key, value in changes.items():
            if value is None:
                config.pop(key, None)
            else:
                config[key] = value
        if "required_ci" in changes and "branch_protection" not in changes:
            branch_protection = config.get("branch_protection")
            if isinstance(branch_protection, dict):
                branches = branch_protection.get("branches")
                if isinstance(branches, dict):
                    required_ci = config.get("required_ci", [])
                    branches[config["base"]] = (
                        required_ci if isinstance(required_ci, list) else []
                    )
        path.write_text(json.dumps(config), encoding="utf-8")
        git(self.repo, "add", ".github/lifecycle.json")
        git(self.repo, "commit", "-m", "Update integration policy")
        self.checkpoint()
        self.assertEqual(main(["review", *self.args]), 0)
        self.candidate = git(self.repo, "rev-parse", "HEAD")

    def configure_reusable_readiness(
        self,
        marker: Path,
        inputs: list[str] | None = None,
        distributions: list[str] | None = None,
    ) -> None:
        command = [
            "python3",
            "-c",
            "from pathlib import Path; import sys; p=Path(sys.argv[1]); "
            "p.write_text(p.read_text()+'x' if p.exists() else 'x')",
            str(marker),
        ]
        self.update_policy(
            readiness_gate={
                "commands": [command],
                "reuse_context": {
                    "deterministic": True,
                    "inputs": inputs or [],
                    "environment": ["PATH", "PYTHONHASHSEED"],
                    "python": "python3",
                    "distributions": distributions or [],
                },
            }
        )

    def call(self, command: str = "integrate") -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = main([command, *self.args])
        return result, output.getvalue()

    def remote_feature(self) -> str:
        return git(self.repo, "ls-remote", "--heads", "origin", "refs/heads/feature/example")

    def working_branch(self, output: str) -> str:
        result = json.loads(output)
        branch = result["working_branch"]
        self.assertRegex(branch, r"^feature/next-[0-9a-f]{32}$")
        return branch

    def test_integration_merges_synchronizes_and_cleans_up(self) -> None:
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 0, output)
        self.assertEqual(self.fake.created, 1)
        self.assertEqual(self.fake.merged, 1)
        working_branch = self.working_branch(output)
        self.assertEqual(git(self.repo, "branch", "--show-current"), working_branch)
        self.assertEqual(self.remote_feature(), "")
        self.assertEqual(git(self.repo, "branch", "--list", "feature/example"), "")
        self.assertNotEqual(git(self.repo, "branch", "--list", working_branch), "")
        self.assertEqual(
            git(self.repo, "ls-remote", "--heads", "origin", f"refs/heads/{working_branch}"),
            "",
        )
        git(self.repo, "merge-base", "--is-ancestor", self.candidate, "HEAD")
        result, output = self.call("resume")
        self.assertEqual(result, 0, output)
        self.assertEqual(self.working_branch(output), working_branch)
        self.assertEqual(self.fake.created, 1)
        self.assertEqual(self.fake.merged, 1)

    def test_integration_rejects_workspace_change_after_checkpoint(self) -> None:
        self.approve()
        (self.repo / "unassigned-local.txt").write_text(
            "must be assigned before integration\n",
            encoding="utf-8",
        )

        result, output = self.call()

        self.assertEqual(result, 2)
        self.assertIn("Workspace changed after the latest checkpoint", output)
        self.assertEqual(self.fake.created, 0)
        self.assertEqual(self.fake.merged, 0)
        self.assertEqual(self.remote_feature(), "")

    def test_exact_readiness_context_reuses_success_and_records_reason(self) -> None:
        marker = self.base / "readiness-runs.txt"
        self.configure_reusable_readiness(marker)
        self.assertEqual(marker.read_text(encoding="utf-8"), "x")
        self.approve()

        result, output = self.call()

        self.assertEqual(result, 0, output)
        self.assertEqual(marker.read_text(encoding="utf-8"), "x")
        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        evidence = json.loads(
            (directory / "integration-evidence.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            evidence["readiness_reuse"],
            {"reused": True, "reason": "exact-context-match"},
        )

    def test_changed_git_toolchain_reruns_readiness_gate(self) -> None:
        marker = self.base / "readiness-runs.txt"
        self.configure_reusable_readiness(marker)
        self.approve()

        real_git = shutil.which("git")
        self.assertIsNotNone(real_git)
        wrapper = self.base / "git-wrapper"
        wrapper.write_text(
            f"#!/bin/sh\nexec {shlex.quote(real_git)} \"$@\"\n"
            "# identical behavior, different toolchain identity\n",
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
        original_which = shutil.which
        with patch(
            "eng_lifecycle.cli.shutil.which",
            side_effect=lambda name: str(wrapper)
            if name == "git"
            else original_which(name),
        ):
            result, output = self.call()

        self.assertEqual(result, 0, output)
        self.assertEqual(marker.read_text(encoding="utf-8"), "xx")
        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        evidence = json.loads(
            (directory / "integration-evidence.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            evidence["readiness_reuse"],
            {"reused": False, "reason": "context-changed"},
        )

    def test_legacy_evidence_without_reuse_context_reruns_gate(self) -> None:
        marker = self.base / "readiness-runs.txt"
        command = [
            "python3",
            "-c",
            "from pathlib import Path; import sys; p=Path(sys.argv[1]); "
            "p.write_text(p.read_text()+'x' if p.exists() else 'x')",
            str(marker),
        ]
        self.update_policy(readiness_gate={"commands": [command]})
        self.approve()

        result, output = self.call()

        self.assertEqual(result, 0, output)
        self.assertEqual(marker.read_text(encoding="utf-8"), "xx")
        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        evidence = json.loads(
            (directory / "integration-evidence.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            evidence["readiness_reuse"],
            {"reused": False, "reason": "not-configured"},
        )

    def test_changed_readiness_environment_reruns_gate(self) -> None:
        marker = self.base / "readiness-runs.txt"
        self.configure_reusable_readiness(marker)
        self.approve()

        with patch.dict(os.environ, {"PYTHONHASHSEED": "123"}):
            result, output = self.call()

        self.assertEqual(result, 0, output)
        self.assertEqual(marker.read_text(encoding="utf-8"), "xx")
        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        evidence = json.loads(
            (directory / "integration-evidence.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            evidence["readiness_reuse"],
            {"reused": False, "reason": "context-changed"},
        )

    def test_changed_ignored_readiness_input_reruns_gate(self) -> None:
        (self.repo / ".gitignore").write_text("runtime.json\n", encoding="utf-8")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "commit", "-m", "Ignore readiness runtime input")
        (self.repo / "runtime.json").write_text("before\n", encoding="utf-8")
        marker = self.base / "readiness-runs.txt"
        self.configure_reusable_readiness(marker, ["runtime.json"])
        self.approve()

        (self.repo / "runtime.json").write_text("after\n", encoding="utf-8")
        result, output = self.call()

        self.assertEqual(result, 0, output)
        self.assertEqual(marker.read_text(encoding="utf-8"), "xx")
        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        evidence = json.loads(
            (directory / "integration-evidence.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            evidence["readiness_reuse"],
            {"reused": False, "reason": "context-changed"},
        )

    def test_unavailable_dependency_probe_reruns_gate(self) -> None:
        marker = self.base / "readiness-runs.txt"
        self.configure_reusable_readiness(
            marker, distributions=["robe-test-missing-dependency"]
        )
        self.approve()

        result, output = self.call()

        self.assertEqual(result, 0, output)
        self.assertEqual(marker.read_text(encoding="utf-8"), "xx")
        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        evidence = json.loads(
            (directory / "integration-evidence.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            evidence["readiness_reuse"],
            {"reused": False, "reason": "python-probe-failed"},
        )

    def test_integration_blocks_when_base_branch_is_unprotected(self) -> None:
        self.fake.branch_protection = None
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("Branch protection is noncompliant", output)
        self.assertEqual(self.remote_feature(), "")
        self.assertEqual(self.fake.created, 0)
        self.assertEqual(self.fake.merged, 0)

    def test_integration_requires_complete_branch_mapping(self) -> None:
        self.fake.branches.append({"name": "main"})
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("must exactly cover existing integration branches", output)
        self.assertEqual(self.remote_feature(), "")

    def test_integration_requires_explicit_branch_mapping(self) -> None:
        self.update_policy(branch_protection=None)
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("must explicitly list all existing", output)
        self.assertEqual(self.remote_feature(), "")

    def test_verify_protection_reports_private_free_exception(self) -> None:
        self.update_policy(
            branch_protection={"exception": "github-free-private"}
        )
        self.fake.private = True
        self.fake.github_free_restriction = True
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = main(["verify-protection", "--repo", str(self.repo)])
        self.assertEqual(result, 1)
        self.assertIn('"status": "exception"', output.getvalue())

        self.fake.private = False
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = main(["verify-protection", "--repo", str(self.repo)])
        self.assertEqual(result, 2)
        self.assertIn("confirmed private repository", output.getvalue())

    def test_verify_protection_reports_branchless_private_exception(self) -> None:
        self.update_policy(
            branch_protection={"exception": "github-free-private"}
        )
        self.fake.private = True
        self.fake.branches = []
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = main(["verify-protection", "--repo", str(self.repo)])
        self.assertEqual(result, 1)
        self.assertIn('"status": "exception"', output.getvalue())
        self.assertIn('"branches": []', output.getvalue())
        self.assertIn("No existing main, master, or develop branches", output.getvalue())

        self.fake.private = False
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = main(["verify-protection", "--repo", str(self.repo)])
        self.assertEqual(result, 2)
        self.assertIn("confirmed private repository", output.getvalue())

    def test_integration_blocks_required_approvals_and_missing_policy_checks(self) -> None:
        assert self.fake.branch_protection is not None
        reviews = self.fake.branch_protection["required_pull_request_reviews"]
        assert isinstance(reviews, dict)
        reviews["required_approving_review_count"] = 1
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("independent reviewer approvals", output)
        self.assertEqual(self.remote_feature(), "")

        assert self.fake.branch_protection is not None
        self.fake.branch_protection["required_pull_request_reviews"] = {
            "required_approving_review_count": 0,
            "require_code_owner_reviews": False,
            "require_last_push_approval": False,
        }
        self.fake.branch_protection["required_status_checks"] = {
            "contexts": [],
            "checks": [],
        }
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("missing required CI checks", output)
        self.assertEqual(self.remote_feature(), "")

    def test_integration_blocks_ruleset_bypass_actors(self) -> None:
        self.fake.active_rules = [
            {
                "type": "pull_request",
                "ruleset_id": 14,
                "ruleset_source_type": "Repository",
                "parameters": {
                    "required_approving_review_count": 0,
                    "required_review_thread_resolution": True,
                },
            }
        ]
        self.fake.rulesets[14] = {
            "enforcement": "active",
            "bypass_actors": [{"actor_type": "RepositoryRole"}],
        }
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("ruleset has bypass actors", output)
        self.assertEqual(self.remote_feature(), "")

    def test_resume_after_working_branch_creation_interruption_reuses_branch(self) -> None:
        self.approve()
        original = run_git
        interrupted = False

        def create_then_interrupt(root: Path, args: list[str], **kwargs):
            nonlocal interrupted
            result = original(root, args, **kwargs)
            if (
                not interrupted
                and args[:2] == ["switch", "-c"]
                and args[2].startswith("feature/next-")
            ):
                interrupted = True
                raise LifecycleError("interrupted after working branch creation")
            return result

        with patch("eng_lifecycle.integration.run_git", side_effect=create_then_interrupt):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("interrupted", output)
        working_branch = git(self.repo, "branch", "--show-current")
        self.assertRegex(working_branch, r"^feature/next-[0-9a-f]{32}$")
        result, output = self.call("resume")
        self.assertEqual(result, 0, output)
        self.assertEqual(self.working_branch(output), working_branch)
        self.assertEqual(
            git(
                self.repo,
                "branch",
                "--format=%(refname:short)",
                "--list",
                "feature/next-*",
            ).splitlines(),
            [working_branch],
        )

    def test_generated_branch_collision_retries_without_overwriting(self) -> None:
        self.approve()
        local_collision = "a" * 32
        remote_collision = "b" * 32
        selected = "c" * 32
        local_branch = f"feature/next-{local_collision}"
        remote_branch = f"feature/next-{remote_collision}"
        git(self.repo, "branch", local_branch, "develop")
        local_tip = git(self.repo, "rev-parse", f"refs/heads/{local_branch}")
        git(self.repo, "push", "origin", f"develop:refs/heads/{remote_branch}")
        remote_tip = git(self.repo, "ls-remote", "--heads", "origin", f"refs/heads/{remote_branch}").split()[0]
        generated = iter((local_collision, remote_collision, selected))
        with patch(
            "eng_lifecycle.integration.uuid.uuid4",
            side_effect=lambda: SimpleNamespace(hex=next(generated)),
        ):
            result, output = self.call()
        self.assertEqual(result, 0, output)
        self.assertEqual(self.working_branch(output), f"feature/next-{selected}")
        self.assertEqual(
            git(self.repo, "rev-parse", f"refs/heads/{local_branch}"),
            local_tip,
        )
        self.assertEqual(
            git(self.repo, "ls-remote", "--heads", "origin", f"refs/heads/{remote_branch}").split()[0],
            remote_tip,
        )

    def test_resume_does_not_replace_work_on_generated_branch(self) -> None:
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 0, output)
        working_branch = self.working_branch(output)
        (self.repo / "later.txt").write_text("keep this work\n", encoding="utf-8")
        git(self.repo, "add", "later.txt")
        git(self.repo, "commit", "-m", "Work after integration")
        work_commit = git(self.repo, "rev-parse", "HEAD")
        result, output = self.call("resume")
        self.assertEqual(result, 2)
        self.assertIn("Workspace changed after the latest checkpoint", output)
        self.assertEqual(git(self.repo, "branch", "--show-current"), working_branch)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), work_commit)
        self.assertEqual((self.repo / "later.txt").read_text(encoding="utf-8"), "keep this work\n")

    def test_no_approval_blocks_all_remote_actions(self) -> None:
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("missing", output.lower())
        self.assertEqual(self.remote_feature(), "")
        self.assertEqual(self.fake.created, 0)

    def test_missing_policy_blocks_before_push(self) -> None:
        self.update_policy(required_ci=[])
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("required_ci", output)
        self.assertEqual(self.remote_feature(), "")

    def test_absent_ci_policy_blocks_before_push(self) -> None:
        self.update_policy(required_ci=None)
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("required_ci", output)
        self.assertEqual(self.remote_feature(), "")

    def test_missing_review_policy_blocks_before_push(self) -> None:
        self.update_policy(required_review=None)
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("required_review", output)
        self.assertEqual(self.remote_feature(), "")

    def test_unsupported_merge_strategy_blocks_before_push(self) -> None:
        self.update_policy(merge_strategy="squash")
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("merge commits only", output)
        self.assertEqual(self.remote_feature(), "")

    def test_divergent_local_base_blocks_before_push(self) -> None:
        self.approve()
        tree = git(self.repo, "rev-parse", "develop^{tree}")
        base = git(self.repo, "rev-parse", "develop")
        other = git(self.repo, "commit-tree", tree, "-p", base, "-m", "Unpushed base change")
        git(self.repo, "update-ref", "refs/heads/develop", other, base)
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("Local base is ahead", output)
        self.assertEqual(self.remote_feature(), "")
        self.assertEqual(self.fake.merged, 0)

    def test_remote_base_change_blocks_before_push(self) -> None:
        self.approve()
        clone = self.base / "other-base"
        subprocess.run(
            ["git", "clone", "-b", "develop", str(self.bare), str(clone)],
            check=True, capture_output=True, text=True,
        )
        git(clone, "config", "user.name", "Integration Test")
        git(clone, "config", "user.email", "integration@example.invalid")
        (clone / "base.txt").write_text("new base\n", encoding="utf-8")
        git(clone, "add", "base.txt")
        git(clone, "commit", "-m", "Advance base")
        git(clone, "push", "origin", "develop")
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("Remote base changed", output)
        self.assertEqual(self.remote_feature(), "")
        self.assertEqual(self.fake.merged, 0)

    def test_final_verification_failure_blocks_push(self) -> None:
        self.update_policy(integration_gate={"commands": [["python3", "-c", "raise SystemExit(4)"]]})
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("Integration check failed", output)
        self.assertEqual(self.remote_feature(), "")

    def test_final_verification_has_no_interactive_input(self) -> None:
        self.update_policy(integration_gate={"commands": [[
            "python3", "-c", "import sys; assert sys.stdin.read() == ''",
        ]]})
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 0, output)

    def test_final_verification_mutating_candidate_blocks_push(self) -> None:
        self.update_policy(integration_gate={"commands": [[
            "python3", "-c", "open('README.md', 'w').write('changed')",
        ]]})
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("worktree is dirty", output.lower())
        self.assertEqual(self.remote_feature(), "")

    def test_unauthorized_integration_check_is_not_run(self) -> None:
        marker = self.base / "sensitive-check-ran"
        self.update_policy(integration_gate={"commands": [{
            "argv": ["python3", "-c", f"open({str(marker)!r}, 'w').write('ran')"],
            "authorization": "database",
        }]})
        self.approve()
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("requires authorization", output)
        self.assertFalse(marker.exists())
        self.assertEqual(self.remote_feature(), "")

    def test_missing_check_times_out_without_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["statusCheckRollup"] = []
        with patch("eng_lifecycle.integration.monotonic", side_effect=itertools.count(0, 1000)):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("Timed out", output)
        self.assertEqual(self.fake.merged, 0)

    def test_pending_ci_and_unknown_mergeability_are_polled(self) -> None:
        self.approve()
        self.fake.create_pr()
        original = self.fake.command
        views = 0

        def eventually_ready(root: Path, args: list[str]) -> str:
            nonlocal views
            if args[:2] == ["pr", "view"]:
                views += 1
                assert self.fake.pr is not None
                if views == 1:
                    self.fake.pr["statusCheckRollup"] = []
                elif views == 2:
                    self.fake.pr["statusCheckRollup"] = [
                        self.fake.ci_check()
                    ]
                    self.fake.pr["mergeable"] = "UNKNOWN"
                else:
                    self.fake.pr["mergeable"] = "MERGEABLE"
            return original(root, args)

        with patch("eng_lifecycle.integration.gh", side_effect=eventually_ready), \
                patch("eng_lifecycle.integration.sleep") as sleep:
            result, output = self.call()
        self.assertEqual(result, 0, output)
        self.assertEqual(sleep.call_count, 2)

    def test_interrupted_ci_wait_resumes_same_run_without_repeating_push_or_pr(self) -> None:
        self.approve()
        original = self.fake.command
        run_id = 49582496548

        def pending_after_create(root: Path, args: list[str]) -> str:
            result = original(root, args)
            if args[:2] == ["pr", "create"]:
                assert self.fake.pr is not None
                self.fake.pr["statusCheckRollup"] = [
                    self.fake.ci_check(status="IN_PROGRESS", run_id=run_id)
                ]
            return result

        with patch("eng_lifecycle.integration.gh", side_effect=pending_after_create), \
                patch("eng_lifecycle.integration.sleep", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                main(["integrate", *self.args])

        assert self.fake.pr is not None
        self.assertEqual(self.fake.created, 1)
        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        state_path = directory / "integration-state.json"
        interrupted_state = json.loads(state_path.read_text(encoding="utf-8"))
        first_execution = interrupted_state["active_execution_id"]
        self.assertEqual(
            interrupted_state["ci_checks"]["unit"]["run_id"], str(run_id)
        )
        self.fake.pr["statusCheckRollup"] = [self.fake.ci_check(run_id=run_id)]

        with patch(
            "eng_lifecycle.integration.run_git", wraps=integration_run_git
        ) as git_spy:
            result, output = self.call("resume")

        self.assertEqual(result, 0, output)
        self.assertEqual(self.fake.created, 1)
        self.assertEqual(self.fake.merged, 1)
        pushes = [
            call for call in git_spy.call_args_list
            if len(call.args) > 1
            and call.args[1]
            and call.args[1][0] == "push"
            and not any(
                argument.startswith("--force-with-lease=")
                for argument in call.args[1]
            )
        ]
        self.assertEqual(pushes, [])
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["identity"]["candidate_commit"], self.candidate)
        self.assertEqual(state["ci_checks"]["unit"]["run_id"], str(run_id))
        events = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in (directory / "integration-events" / state["integration_id"]).glob(
                "*.json"
            )
        ]
        recovered = next(
            event for event in events
            if event["event_type"] == "interruption_recovered"
        )
        self.assertEqual(recovered["details"]["previous_execution_id"], first_execution)
        self.assertTrue(
            any(event["event_type"] == "ci_wait_interrupted" for event in events)
        )
        command_event = json.loads(
            (
                git_dir(self.repo)
                / "engineering-lifecycle-events"
                / f"{state['active_execution_id']}.json"
            ).read_text(encoding="utf-8")
        )
        self.assertEqual(command_event["integration_id"], state["integration_id"])
        self.assertEqual(command_event["candidate_commit"], self.candidate)

    def test_interrupted_after_ci_success_reuses_only_matching_check_identity(self) -> None:
        self.approve()
        self.fake.create_pr()
        with patch(
            "eng_lifecycle.integration.validate_review_opinions",
            side_effect=KeyboardInterrupt,
        ):
            with self.assertRaises(KeyboardInterrupt):
                main(["integrate", *self.args])

        assert self.fake.pr is not None
        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        state_path = directory / "integration-state.json"
        interrupted_state = json.loads(state_path.read_text(encoding="utf-8"))
        first_execution = interrupted_state["active_execution_id"]
        self.assertEqual(interrupted_state["ci_status"], "passed")

        result, output = self.call("resume")

        self.assertEqual(result, 0, output)
        self.assertEqual(self.fake.merged, 1)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        events = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in (directory / "integration-events" / state["integration_id"]).glob(
                "*.json"
            )
        ]
        reused = next(
            event for event in events
            if event["event_type"] == "ci_result_reused"
            and event["execution_id"] != first_execution
        )
        self.assertEqual(reused["details"]["status"], "passed")
        self.assertEqual(
            reused["details"]["checks"]["unit"]["candidate_commit"], self.candidate
        )
        self.assertEqual(self.fake.created, 0)

    def test_changed_ci_identity_invalidates_a_previously_passed_result(self) -> None:
        self.approve()
        self.fake.create_pr()
        with patch(
            "eng_lifecycle.integration.validate_review_opinions",
            side_effect=KeyboardInterrupt,
        ):
            with self.assertRaises(KeyboardInterrupt):
                main(["integrate", *self.args])

        assert self.fake.pr is not None
        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        state_path = directory / "integration-state.json"
        interrupted_state = json.loads(state_path.read_text(encoding="utf-8"))
        first_execution = interrupted_state["active_execution_id"]
        self.fake.pr["statusCheckRollup"] = [self.fake.ci_check(run_id=456)]

        result, output = self.call("resume")

        self.assertEqual(result, 0, output)
        self.assertEqual(self.fake.merged, 1)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        events = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in (directory / "integration-events" / state["integration_id"]).glob(
                "*.json"
            )
        ]
        changed = next(
            event for event in events
            if event["event_type"] == "ci_identity_changed"
            and event["execution_id"] != first_execution
        )
        self.assertTrue(changed["details"]["previous_result_invalidated"])
        self.assertFalse(
            any(
                event["event_type"] == "ci_result_reused"
                and event["execution_id"] != first_execution
                for event in events
            )
        )

    def test_unknown_ci_status_is_reported_instead_of_waited_as_pending(self) -> None:
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["statusCheckRollup"] = [
            self.fake.ci_check(status="UNRECOGNIZED")
        ]

        result, output = self.call()

        self.assertEqual(result, 2)
        self.assertIn("Unknown CI check status", output)
        self.assertEqual(self.fake.merged, 0)

    def test_skipped_and_duplicate_required_checks_fail_closed(self) -> None:
        pr: dict[str, object] = {"statusCheckRollup": [
            {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
            {"name": "unit", "status": "COMPLETED", "conclusion": "SKIPPED"},
        ]}
        with self.assertRaisesRegex(LifecycleError, "failed or was skipped"):
            required_checks(pr, ["unit"])
        pr["statusCheckRollup"] = [
            {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
            {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
        ]
        with self.assertRaisesRegex(LifecycleError, "Ambiguous duplicate"):
            required_checks(pr, ["unit"])

    def test_missing_pull_request_base_sha_fails_closed(self) -> None:
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["baseRefOid"] = None
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("baseRefOid", output)
        self.assertEqual(self.remote_feature(), "")

    def test_failing_ci_and_unresolved_reviews_block_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["statusCheckRollup"] = [
            {"name": "unit", "status": "COMPLETED", "conclusion": "FAILURE"}
        ]
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("required CI", output)
        self.assertEqual(self.fake.merged, 0)
        self.fake.pr["statusCheckRollup"] = [
            self.fake.ci_check()
        ]
        self.fake.unresolved = True
        result, output = self.call("resume")
        self.assertEqual(result, 2)
        self.assertIn("unresolved", output)
        self.assertEqual(self.fake.merged, 0)

    def test_missing_required_review_blocks_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["reviewDecision"] = None
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("review policy", output)
        self.assertEqual(self.fake.merged, 0)

    def test_self_review_does_not_satisfy_required_review(self) -> None:
        self.approve()
        self.fake.create_pr()
        self.fake.review_author = "Contributor"
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("No independent approving", output)
        self.assertEqual(self.fake.merged, 0)

    def test_unverifiable_pr_author_blocks_integration(self) -> None:
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["author"] = None
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("author cannot be verified", output)
        self.assertEqual(self.remote_feature(), "")

    def test_partial_graphql_error_blocks_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        original = self.fake.json_call

        def partial(root: Path, args: list[str]) -> str:
            response = original(root, args)
            if args[:2] == ["api", "graphql"]:
                assert isinstance(response, dict)
                response["errors"] = [{"message": "Incomplete data"}]
            return json.dumps(response)

        with patch("eng_lifecycle.integration.gh", side_effect=partial):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("state cannot be verified", output)
        self.assertEqual(self.fake.merged, 0)

    def test_stale_review_on_older_commit_blocks_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        self.fake.review_commit = git(self.repo, "rev-parse", "develop")
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("bound to the approved candidate", output)
        self.assertEqual(self.fake.merged, 0)

    def test_candidate_review_rechecked_before_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        original = self.fake.command
        reviews = 0

        def stale_on_recheck(root: Path, args: list[str]) -> str:
            nonlocal reviews
            if args[:2] == ["api", "graphql"] and any("latestOpinionatedReviews" in arg for arg in args):
                reviews += 1
                if reviews == 2:
                    self.fake.review_commit = git(self.repo, "rev-parse", "develop")
            return original(root, args)

        with patch("eng_lifecycle.integration.gh", side_effect=stale_on_recheck):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("bound to the approved candidate", output)
        self.assertEqual(self.fake.merged, 0)

    def test_paginated_review_changes_requested_block_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        original = self.fake.command

        def paginated(root: Path, args: list[str]) -> str:
            if args[:2] == ["api", "graphql"] and any("latestOpinionatedReviews" in arg for arg in args):
                if "cursor=next" in args:
                    nodes = [{"state": "CHANGES_REQUESTED"}]
                    page = {"hasNextPage": False, "endCursor": None}
                else:
                    nodes = [{"state": "APPROVED", "commit": {"oid": self.candidate},
                              "author": {"login": "reviewer"}}]
                    page = {"hasNextPage": True, "endCursor": "next"}
                return json.dumps({"data": {"repository": {"pullRequest": {
                    "latestOpinionatedReviews": {"nodes": nodes, "pageInfo": page}
                }}}})
            return original(root, args)

        with patch("eng_lifecycle.integration.gh", side_effect=paginated):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("changes requested", output)
        self.assertEqual(self.fake.merged, 0)

    def test_malformed_review_response_blocks_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        original = self.fake.command

        def malformed(root: Path, args: list[str]) -> str:
            if args[:2] == ["api", "graphql"] and any("latestOpinionatedReviews" in arg for arg in args):
                return json.dumps({"data": {"repository": {"pullRequest": {
                    "latestOpinionatedReviews": {
                        "nodes": [{"state": "APPROVED", "commit": None, "author": None}],
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                    }
                }}}})
            return original(root, args)

        with patch("eng_lifecycle.integration.gh", side_effect=malformed):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("no commit or author", output)
        self.assertEqual(self.fake.merged, 0)

    def test_concurrent_integration_blocked_and_lock_released(self) -> None:
        self.approve()
        other = self.base / "other-worktree"
        git(self.repo, "worktree", "add", "--detach", str(other))
        with integration_lock(other, "feature/example"):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("already running", output)
        self.assertEqual(self.remote_feature(), "")
        result, output = self.call("resume")
        self.assertEqual(result, 0, output)

    def test_paginated_unresolved_thread_blocks_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        original = self.fake.command

        def paginated(root: Path, args: list[str]) -> str:
            if args[:2] == ["api", "graphql"] and any("reviewThreads" in arg for arg in args):
                second = "cursor=next" in args
                return json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": {
                    "nodes": [{"isResolved": not second}],
                    "pageInfo": {"hasNextPage": not second, "endCursor": None if second else "next"},
                }}}}})
            return original(root, args)

        with patch("eng_lifecycle.integration.gh", side_effect=paginated):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("unresolved", output)
        self.assertEqual(self.fake.merged, 0)

    def test_review_pagination_without_cursor_fails_closed(self) -> None:
        self.approve()
        self.fake.create_pr()
        original = self.fake.command

        def malformed(root: Path, args: list[str]) -> str:
            if args[:2] == ["api", "graphql"] and any("latestOpinionatedReviews" in arg for arg in args):
                return json.dumps({"data": {"repository": {"pullRequest": {
                    "latestOpinionatedReviews": {
                        "nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": None},
                    }
                }}}})
            return original(root, args)

        with patch("eng_lifecycle.integration.gh", side_effect=malformed):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("review pagination", output)
        self.assertEqual(self.fake.merged, 0)

    def test_review_change_after_checks_blocks_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        original = self.fake.command
        views = 0

        def changed_review(root: Path, args: list[str]) -> str:
            nonlocal views
            if args[:2] == ["pr", "view"]:
                views += 1
                if views == 2:
                    assert self.fake.pr is not None
                    self.fake.pr["reviewDecision"] = "CHANGES_REQUESTED"
            return original(root, args)

        with patch("eng_lifecycle.integration.gh", side_effect=changed_review):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("review policy", output)
        self.assertEqual(self.fake.merged, 0)

    def test_ci_regression_after_checks_blocks_merge(self) -> None:
        self.approve()
        self.fake.create_pr()
        original = self.fake.command
        views = 0

        def changed_checks(root: Path, args: list[str]) -> str:
            nonlocal views
            if args[:2] == ["pr", "view"]:
                views += 1
                if views == 2:
                    assert self.fake.pr is not None
                    self.fake.pr["statusCheckRollup"] = [
                        {"name": "unit", "status": "COMPLETED", "conclusion": "FAILURE"}
                    ]
            return original(root, args)

        with patch("eng_lifecycle.integration.gh", side_effect=changed_checks):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("required CI", output)
        self.assertEqual(self.fake.merged, 0)

    def test_explicit_no_review_policy_allows_unreviewed_pr(self) -> None:
        self.update_policy(required_review=False)
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["reviewDecision"] = None
        self.fake.review_state = None
        result, output = self.call()
        self.assertEqual(result, 0, output)
        self.assertEqual(self.fake.merged, 1)

    def test_optional_review_does_not_bypass_github_required_review(self) -> None:
        self.update_policy(required_review=False)
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["reviewDecision"] = "REVIEW_REQUIRED"
        self.fake.review_state = None
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("review policy", output)
        self.assertEqual(self.fake.merged, 0)

    def test_optional_review_with_missing_decision_fails_closed(self) -> None:
        self.update_policy(required_review=False)
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        del self.fake.pr["reviewDecision"]
        self.fake.review_state = None
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("review decision", output)
        self.assertEqual(self.fake.merged, 0)

    def test_optional_review_does_not_bypass_failed_ci(self) -> None:
        self.update_policy(required_review=False)
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["reviewDecision"] = None
        self.fake.review_state = None
        self.fake.pr["statusCheckRollup"] = [
            {"name": "unit", "status": "COMPLETED", "conclusion": "FAILURE"}
        ]
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("required CI", output)
        self.assertEqual(self.fake.merged, 0)

    def test_optional_review_still_blocks_requested_changes(self) -> None:
        self.update_policy(required_review=False)
        self.approve()
        self.fake.create_pr()
        assert self.fake.pr is not None
        self.fake.pr["reviewDecision"] = None
        self.fake.review_state = "CHANGES_REQUESTED"
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("changes requested", output)
        self.assertEqual(self.fake.merged, 0)

    def test_resume_after_merge_and_local_sync(self) -> None:
        self.approve()
        with patch("eng_lifecycle.integration.remote_feature_tip", side_effect=LifecycleError("interrupted")):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("interrupted", output)
        self.assertEqual(self.fake.merged, 1)
        self.assertEqual(git(self.repo, "branch", "--show-current"), "develop")
        self.assertNotEqual(self.remote_feature(), "")
        result, output = self.call("resume")
        self.assertEqual(result, 0, output)
        self.assertEqual(self.fake.merged, 1)
        self.assertEqual(self.remote_feature(), "")

    def test_ambiguous_merge_outcome_reconciles_without_retry(self) -> None:
        self.approve()
        self.fake.create_pr()
        self.fake.merge_error_after_apply = True
        base_before = git(self.repo, "ls-remote", "origin", "refs/heads/develop").split()[0]

        result, output = self.call()

        self.assertEqual(result, 2)
        self.assertIn("unknown outcome", output)
        self.assertEqual(self.fake.merged, 1)
        assert self.fake.pr is not None
        self.assertEqual(self.fake.pr["state"], "OPEN")
        base_after = git(self.repo, "ls-remote", "origin", "refs/heads/develop").split()[0]
        self.assertNotEqual(base_after, base_before)

        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        state_path = directory / "integration-state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        attempt = state["merge_attempt"]
        attempt_id = attempt["attempt_id"]
        attempt_execution = attempt["execution_id"]
        self.assertEqual(attempt["candidate_commit"], self.candidate)
        self.assertEqual(attempt["pr_number"], 7)
        self.assertEqual(attempt["status"], "unknown")
        self.assertIn("timed out", attempt["command_error"])

        events_path = directory / "integration-events" / state["integration_id"]
        events = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in events_path.glob("*.json")
        ]
        started = next(
            event for event in events
            if event["event_type"] == "merge_started"
        )
        self.assertEqual(started["details"]["attempt_id"], attempt_id)
        self.assertEqual(started["execution_id"], attempt_execution)

        result, output = self.call("resume")

        self.assertEqual(result, 2)
        self.assertIn("still reports the PR as OPEN", output)
        self.assertEqual(self.fake.merged, 1)
        self.assertEqual(self.fake.created, 0)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["operations"]["merge"], "unknown")
        self.assertEqual(state["merge_attempt"]["attempt_id"], attempt_id)

        self.fake.pr["state"] = "MERGED"
        self.fake.pr["mergeCommit"] = {"oid": base_after}
        result, output = self.call("resume")

        self.assertEqual(result, 0, output)
        self.assertEqual(self.fake.merged, 1)
        self.assertEqual(self.fake.created, 0)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["operations"]["merge"], "completed")
        self.assertEqual(state["merge_attempt"]["status"], "confirmed_merged")
        events = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in events_path.glob("*.json")
        ]
        reconciled = next(
            event for event in events
            if event["event_type"] == "merge_attempt_reconciled"
        )
        self.assertEqual(reconciled["details"]["attempt_id"], attempt_id)
        self.assertEqual(reconciled["details"]["outcome"], "merged")

    def test_legacy_started_merge_state_does_not_retry_open_pr(self) -> None:
        self.approve()
        self.fake.create_pr()

        def interrupted_before_merge(root: Path, args: list[str]) -> str:
            if args[:2] == ["pr", "merge"]:
                raise KeyboardInterrupt
            return self.fake.command(root, args)

        with patch("eng_lifecycle.integration.gh", side_effect=interrupted_before_merge):
            with self.assertRaises(KeyboardInterrupt):
                main(["integrate", *self.args])

        directory = next((git_dir(self.repo) / "engineering-lifecycle").iterdir())
        state_path = directory / "integration-state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["operations"]["merge"], "started")
        state.pop("merge_attempt")
        state_path.write_text(json.dumps(state), encoding="utf-8")

        result, output = self.call("resume")

        self.assertEqual(result, 2)
        self.assertIn("still reports the PR as OPEN", output)
        self.assertEqual(self.fake.merged, 0)
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["operations"]["merge"], "unknown")
        self.assertTrue(state["merge_attempt"]["recovered_from_legacy_state"])
        self.assertEqual(state["merge_attempt"]["status"], "unknown")

    def test_remote_branch_race_is_blocked_by_lease(self) -> None:
        self.approve()
        remote_change = self.base / "remote-change"
        original_run_git = run_git

        def race(
            root: Path, args: list[str], *, check: bool = True, capture_output: bool = True
        ):
            if args and args[0] == "push" and any(arg.startswith("--force-with-lease=") for arg in args):
                subprocess.run(
                    ["git", "clone", "-b", "feature/example", str(self.bare), str(remote_change)],
                    check=True, capture_output=True, text=True,
                )
                git(remote_change, "config", "user.name", "Integration Test")
                git(remote_change, "config", "user.email", "integration@example.invalid")
                (remote_change / "later.txt").write_text("later\n", encoding="utf-8")
                git(remote_change, "add", "later.txt")
                git(remote_change, "commit", "-m", "Remote advanced")
                git(remote_change, "push", "origin", "feature/example")
            return original_run_git(root, args, check=check, capture_output=capture_output)

        with patch("eng_lifecycle.integration.run_git", side_effect=race):
            result, output = self.call()
        self.assertEqual(result, 2, output)
        self.assertIn("stale info", output)
        self.assertNotEqual(self.remote_feature(), "")
        self.assertNotEqual(self.remote_feature().split()[0], self.candidate)
        self.assertNotEqual(git(self.repo, "branch", "--list", "feature/example"), "")

    def test_resume_after_pr_creation_interruption_does_not_duplicate(self) -> None:
        self.approve()
        original = self.fake.command

        def interrupted(root: Path, args: list[str]) -> str:
            result = original(root, args)
            if args[:2] == ["pr", "create"]:
                raise LifecycleError("interrupted after PR creation")
            return result

        with patch("eng_lifecycle.integration.gh", side_effect=interrupted):
            result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("interrupted", output)
        self.assertEqual(self.fake.created, 1)
        result, output = self.call("resume")
        self.assertEqual(result, 0, output)
        self.assertEqual(self.fake.created, 1)
        self.assertEqual(self.fake.merged, 1)

    def test_other_worktree_blocks_branch_cleanup(self) -> None:
        self.approve()
        other = self.base / "other-worktree"
        git(self.repo, "worktree", "add", "--force", str(other), "feature/example")
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("another worktree", output)
        self.assertEqual(self.fake.merged, 1)
        self.assertNotEqual(self.remote_feature(), "")
        self.assertNotEqual(git(self.repo, "branch", "--list", "feature/example"), "")

    def test_changed_candidate_blocks_push(self) -> None:
        self.approve()
        (self.repo / "feature.txt").write_text("changed\n", encoding="utf-8")
        git(self.repo, "add", "feature.txt")
        git(self.repo, "commit", "-m", "Change approved content")
        result, output = self.call()
        self.assertEqual(result, 2)
        self.assertIn("feature branch differs", output)
        self.assertEqual(self.remote_feature(), "")

    def test_tampered_architectural_review_blocks_integration(self) -> None:
        self.approve()
        architecture_review = next(
            (git_dir(self.repo) / "engineering-lifecycle").rglob(
                "architecture-review.json"
            )
        )
        record = json.loads(architecture_review.read_text(encoding="utf-8"))
        record["evidence"] = "Changed after approval."
        architecture_review.write_text(json.dumps(record), encoding="utf-8")

        result, output = self.call()

        self.assertEqual(result, 2)
        self.assertIn("evidence hash", output.lower())
        self.assertEqual(self.fake.created, 0)
        self.assertEqual(self.remote_feature(), "")


if __name__ == "__main__":
    unittest.main()
