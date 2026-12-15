from __future__ import annotations

import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from eng_lifecycle.cli import main


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def configure_identity(repo: Path) -> None:
    git(repo, "config", "user.name", "Workspace Test")
    git(repo, "config", "user.email", "workspace@example.invalid")


class WorkspaceAuditTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.repo = self.base / "repository with spaces"
        self.bare = self.base / "origin.git"
        self.repo.mkdir()
        git(self.repo, "init", "-b", "develop")
        configure_identity(self.repo)
        (self.repo / "README.md").write_text("initial\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-m", "Initial")
        git(self.base, "init", "--bare", str(self.bare))
        git(self.repo, "remote", "add", "origin", str(self.bare))
        git(self.repo, "push", "-u", "origin", "develop")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def command(self, *workspaces: Path) -> tuple[int, dict[str, object]]:
        args = ["workspace-audit", "--repo", str(self.repo)]
        for workspace in workspaces:
            args.extend(["--workspace", str(workspace)])
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(args)
        return result, json.loads(output.getvalue()) if output.getvalue() else {}

    def test_records_worktrees_changes_divergence_and_persistent_evidence(self) -> None:
        (self.repo / "local-only.txt").write_text("local\n", encoding="utf-8")
        git(self.repo, "add", "local-only.txt")
        git(self.repo, "commit", "-m", "Local commit")

        clone = self.base / "remote clone"
        subprocess.run(
            ["git", "clone", "--branch", "develop", str(self.bare), str(clone)],
            check=True,
            capture_output=True,
            text=True,
        )
        configure_identity(clone)
        (clone / "remote-only.txt").write_text("remote\n", encoding="utf-8")
        git(clone, "add", "remote-only.txt")
        git(clone, "commit", "-m", "Remote commit")
        git(clone, "push", "origin", "develop")
        git(self.repo, "fetch", "origin")

        linked_worktree = self.base / "linked worktree"
        git(
            self.repo,
            "worktree",
            "add",
            "-b",
            "feature/audit",
            str(linked_worktree),
        )

        (self.repo / "README.md").write_text("staged\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        (self.repo / "README.md").write_text("unstaged\n", encoding="utf-8")
        untracked = self.repo / "new folder" / "untracked file.txt"
        untracked.parent.mkdir()
        untracked.write_text("untracked\n", encoding="utf-8")
        (linked_worktree / "worktree-only.txt").write_text(
            "worktree\n", encoding="utf-8"
        )

        before_status = git(self.repo, "status", "--porcelain=v1", "--untracked-files=all")
        before_remote = git(self.repo, "rev-parse", "origin/develop")
        result, snapshot = self.command(self.repo, linked_worktree)
        after_status = git(self.repo, "status", "--porcelain=v1", "--untracked-files=all")
        after_remote = git(self.repo, "rev-parse", "origin/develop")

        self.assertEqual(result, 0)
        self.assertTrue(snapshot["complete"])
        self.assertEqual(len(snapshot["repositories"]), 1)
        repository = snapshot["repositories"][0]
        self.assertEqual(len(repository["worktrees"]), 2)
        main_worktree = next(
            item
            for item in repository["worktrees"]
            if item["path"] == str(self.repo.resolve())
        )
        linked = next(
            item
            for item in repository["worktrees"]
            if item["path"] == str(linked_worktree.resolve())
        )

        self.assertEqual(main_worktree["branch"], "develop")
        self.assertEqual(main_worktree["upstream"], "origin/develop")
        self.assertEqual(main_worktree["ahead_by"], 1)
        self.assertEqual(main_worktree["behind_by"], 1)
        self.assertEqual(main_worktree["staged_paths"], ["README.md"])
        self.assertEqual(main_worktree["unstaged_paths"], ["README.md"])
        self.assertEqual(
            main_worktree["untracked_paths"],
            ["new folder/untracked file.txt"],
        )
        self.assertFalse(main_worktree["clean"])
        self.assertEqual(linked["branch"], "feature/audit")
        self.assertEqual(linked["untracked_paths"], ["worktree-only.txt"])
        self.assertEqual(before_status, after_status)
        self.assertEqual(before_remote, after_remote)

        evidence_path = Path(snapshot["evidence_path"])
        self.assertTrue(evidence_path.is_file())
        self.assertEqual(
            snapshot["evidence_sha256"],
            hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
        )
        persisted = json.loads(evidence_path.read_text(encoding="utf-8"))
        self.assertEqual(persisted["audit_id"], snapshot["audit_id"])
        self.assertEqual(persisted["repositories"], snapshot["repositories"])

    def test_inaccessible_worktree_is_reported_as_incomplete(self) -> None:
        linked_worktree = self.base / "linked"
        git(self.repo, "worktree", "add", "-b", "feature/stale", str(linked_worktree))
        linked_worktree.rename(self.base / "moved")

        result, snapshot = self.command(self.repo)

        self.assertEqual(result, 1)
        self.assertFalse(snapshot["complete"])
        missing = next(
            item
            for item in snapshot["repositories"][0]["worktrees"]
            if item["path"] == str(linked_worktree)
        )
        self.assertFalse(missing["path_exists"])
        self.assertEqual(missing["inventory_error"], "worktree path is unavailable")
        self.assertTrue(Path(snapshot["evidence_path"]).is_file())

    def test_unborn_branch_is_a_complete_inventory(self) -> None:
        empty_repository = self.base / "empty repository"
        empty_repository.mkdir()
        git(empty_repository, "init", "-b", "main")

        result, snapshot = self.command(empty_repository)

        self.assertEqual(result, 0)
        self.assertTrue(snapshot["complete"])
        worktree = snapshot["repositories"][0]["worktrees"][0]
        self.assertEqual(worktree["branch"], "main")
        self.assertEqual(worktree["head"], "(initial)")
        self.assertTrue(worktree["clean"])

    def test_invalid_workspace_fails_without_emitting_a_partial_snapshot(self) -> None:
        output = io.StringIO()
        errors = io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            result = main(
                [
                    "workspace-audit",
                    "--repo",
                    str(self.repo),
                    "--workspace",
                    str(self.base / "not-a-repository"),
                ]
            )

        self.assertEqual(result, 2)
        self.assertEqual(output.getvalue(), "")
        self.assertIn("path is not a directory", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
