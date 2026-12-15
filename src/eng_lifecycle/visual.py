from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from .config import LifecycleConfig, LifecycleError
from .evidence import run_command, sha256_bytes, sha256_json
from .gitops import run_git


_VISUAL_SUFFIXES = {
    ".css",
    ".htm",
    ".html",
    ".jsx",
    ".less",
    ".sass",
    ".scss",
    ".svelte",
    ".svg",
    ".svgz",
    ".tsx",
    ".vue",
}
_VISUAL_DIRECTORY_NAMES = {
    ".storybook",
    "components",
    "design-tokens",
    "frontend",
    "pages",
    "screens",
    "storybook",
    "styles",
    "tokens",
    "ui",
    "web",
}
_IMAGE_SUFFIXES = {".avif", ".jpeg", ".jpg", ".png", ".webp"}
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _git_bytes(root: Path, args: list[str], description: str) -> bytes:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        check=False,
        capture_output=True,
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise LifecycleError(f"Unable to read {description} from Git: {detail}")
    return result.stdout


def _git_blob(root: Path, revision: str, path: str) -> bytes:
    return _git_bytes(root, ["cat-file", "blob", f"{revision}:{path}"], path)


def _load_base_policy(
    root: Path, base: str
) -> tuple[str, LifecycleConfig, dict[str, Any] | None]:
    base_commit = run_git(root, ["rev-parse", "--verify", f"{base}^{{commit}}"]).stdout.strip()
    return _load_base_policy_at_commit(root, base_commit)


def _load_base_policy_at_commit(
    root: Path, base_commit: str
) -> tuple[str, LifecycleConfig, dict[str, Any] | None]:
    resolved_commit = run_git(
        root, ["rev-parse", "--verify", f"{base_commit}^{{commit}}"]
    ).stdout.strip()
    if resolved_commit != base_commit:
        raise LifecycleError("Visual evidence references a non-canonical base commit")
    raw_bytes = _git_blob(root, base_commit, ".github/lifecycle.json")
    try:
        raw = json.loads(raw_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise LifecycleError("Base lifecycle configuration is invalid JSON") from error
    if not isinstance(raw, dict):
        raise LifecycleError("Base lifecycle configuration must be a JSON object")
    base_config = LifecycleConfig(root, raw)
    return base_commit, base_config, base_config.visual_verification_gate


def _within(path: str, roots: list[str]) -> bool:
    return any(path == root or path.startswith(root + "/") for root in roots)


def _known_visual_path(path: str) -> bool:
    candidate = Path(path)
    if candidate.suffix.lower() in _VISUAL_SUFFIXES:
        return True
    segments = set(candidate.parts[:-1])
    if segments & _VISUAL_DIRECTORY_NAMES:
        return True
    if ".stories." in candidate.name or ".story." in candidate.name:
        return True
    if candidate.suffix.lower() in _IMAGE_SUFFIXES:
        return bool(
            segments
            & {
                "baseline",
                "baselines",
                "screenshots",
                "snapshot",
                "snapshots",
                "storybook",
                "visual",
            }
        )
    return False


def _changed_paths(root: Path, base_commit: str, candidate: str) -> list[str]:
    output = _git_bytes(
        root,
        [
            "diff",
            "--name-only",
            "--no-renames",
            "-z",
            f"{base_commit}...{candidate}",
        ],
        "candidate path changes",
    )
    try:
        return sorted(path for path in output.decode("utf-8").split("\0") if path)
    except UnicodeDecodeError as error:
        raise LifecycleError("Candidate paths are not valid UTF-8") from error


def _manifest(
    root: Path,
    revision: str,
    policy: dict[str, Any],
    *,
    source: str,
) -> dict[str, Any]:
    raw_bytes = _git_blob(root, revision, policy["baseline_manifest"])
    try:
        manifest = json.loads(raw_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise LifecycleError(f"Visual baseline manifest is invalid: {source}") from error
    if (
        not isinstance(manifest, dict)
        or set(manifest) != {"schema", "version", "files"}
        or type(manifest["schema"]) is not int
        or manifest["schema"] != 1
        or not isinstance(manifest["version"], str)
        or not manifest["version"].strip()
        or not isinstance(manifest["files"], dict)
        or not manifest["files"]
    ):
        raise LifecycleError(f"Visual baseline manifest has an invalid shape: {source}")

    files = manifest["files"]
    for path, expected_hash in files.items():
        if (
            not isinstance(path, str)
            or not _within(path, policy["baseline_paths"])
            or path == policy["baseline_manifest"]
            or not isinstance(expected_hash, str)
            or not _SHA256.fullmatch(expected_hash)
        ):
            raise LifecycleError(
                f"Visual baseline manifest contains an invalid entry: {path!r}"
            )
        if sha256_bytes(_git_blob(root, revision, path)) != expected_hash:
            raise LifecycleError(f"Visual baseline checksum mismatch: {path}")
    missing_scenarios = [
        scenario["id"]
        for scenario in policy["required_scenarios"]
        if scenario["baseline_path"] not in files
    ]
    if missing_scenarios:
        raise LifecycleError(
            "Visual baseline manifest is missing required scenarios: "
            + ", ".join(missing_scenarios)
        )
    return {
        "version": manifest["version"],
        "manifest_sha256": sha256_bytes(raw_bytes),
        "files": files,
        "source_commit": revision,
    }


def _configuration_fingerprint(
    root: Path, candidate: str, paths: list[str]
) -> str:
    fingerprints: dict[str, str] = {}
    for configured_path in paths:
        output = _git_bytes(
            root,
            [
                "ls-tree",
                "-r",
                "--name-only",
                "-z",
                candidate,
                "--",
                configured_path,
            ],
            f"visual configuration path {configured_path}",
        )
        try:
            files = [path for path in output.decode("utf-8").split("\0") if path]
        except UnicodeDecodeError as error:
            raise LifecycleError(
                f"Visual configuration paths are not valid UTF-8: {configured_path}"
            ) from error
        if configured_path in files:
            selected = [configured_path]
        else:
            selected = [
                path
                for path in files
                if path.startswith(configured_path.rstrip("/") + "/")
            ]
        if not selected:
            raise LifecycleError(
                f"Visual configuration path is missing from the candidate: "
                f"{configured_path}"
            )
        for path in selected:
            fingerprints[path] = sha256_bytes(_git_blob(root, candidate, path))
    return sha256_json({"files": dict(sorted(fingerprints.items()))})


def _inspect_candidate(
    root: Path,
    config: LifecycleConfig,
    candidate: str,
    tree: str,
    *,
    base_commit_override: str | None = None,
) -> dict[str, Any]:
    if base_commit_override is None:
        base_commit, base_config, policy = _load_base_policy(root, config.base)
    else:
        base_commit, base_config, policy = _load_base_policy_at_commit(
            root, base_commit_override
        )
    if base_config.base != config.base:
        raise LifecycleError(
            "Candidate lifecycle policy may not change the configured base branch"
        )
    paths = _changed_paths(root, base_commit, candidate)
    candidate_record = {
        "candidate_commit": candidate,
        "candidate_tree": tree,
        "base_commit": base_commit,
        "changed_paths": paths,
    }
    if policy is None:
        visual_paths = [path for path in paths if _known_visual_path(path)]
        if visual_paths:
            raise LifecycleError(
                "Visual changes require a visual_verification_gate in the "
                "configured base lifecycle policy: " + ", ".join(visual_paths)
            )
        return {**candidate_record, "status": "not_applicable"}

    ui_changes = [path for path in paths if _within(path, policy["ui_paths"])]
    baseline_changes = [
        path for path in paths if _within(path, policy["baseline_paths"])
    ]
    uncovered_visual_paths = [
        path
        for path in paths
        if _known_visual_path(path)
        and not _within(path, policy["ui_paths"])
        and not _within(path, policy["baseline_paths"])
    ]
    if uncovered_visual_paths:
        raise LifecycleError(
            "Visual changes are outside configured UI and baseline paths: "
            + ", ".join(uncovered_visual_paths)
        )
    if ui_changes and baseline_changes:
        raise LifecycleError(
            "A candidate may not change visual baselines and UI paths together"
        )
    if baseline_changes:
        unrelated = [
            path for path in paths if not _within(path, policy["baseline_paths"])
        ]
        if unrelated:
            raise LifecycleError(
                "A baseline update candidate may change only baseline paths: "
                + ", ".join(unrelated)
            )
        baseline = _manifest(root, candidate, policy, source="candidate")
        previous_manifest = subprocess.run(
            [
                "git",
                "cat-file",
                "-e",
                f"{base_commit}:{policy['baseline_manifest']}",
            ],
            cwd=root,
            check=False,
            capture_output=True,
        )
        if previous_manifest.returncode == 0:
            old_manifest = _manifest(
                root, base_commit, policy, source="configured base"
            )
        else:
            old_manifest = None
        if old_manifest and baseline["version"] == old_manifest["version"]:
            raise LifecycleError(
                "A visual baseline update must change the manifest version"
            )
        managed_paths = set(baseline["files"])
        if old_manifest:
            managed_paths.update(old_manifest["files"])
        unmanaged_changes = [
            path
            for path in baseline_changes
            if path != policy["baseline_manifest"] and path not in managed_paths
        ]
        if unmanaged_changes:
            raise LifecycleError(
                "Baseline changes must be listed in the versioned manifest: "
                + ", ".join(unmanaged_changes)
            )
        return {
            **candidate_record,
            "status": "baseline_update",
            "policy": policy,
            "policy_sha256": sha256_json(
                base_config.raw["visual_verification_gate"]
            ),
            "baseline": baseline,
        }
    if ui_changes:
        baseline = _manifest(root, base_commit, policy, source="configured base")
        configuration_sha256 = _configuration_fingerprint(
            root, candidate, policy["configuration_paths"]
        )
        return {
            **candidate_record,
            "status": "verification_required",
            "policy": policy,
            "policy_sha256": sha256_json(
                base_config.raw["visual_verification_gate"]
            ),
            "baseline": baseline,
            "verification_config_sha256": configuration_sha256,
        }
    return {**candidate_record, "status": "not_applicable"}


def _validate_report(report: Any, plan: dict[str, Any]) -> None:
    fields = {
        "schema",
        "result",
        "candidate_commit",
        "candidate_tree",
        "baseline",
        "verification_config_sha256",
        "environment",
        "scenarios",
    }
    if not isinstance(report, dict) or set(report) != fields:
        raise LifecycleError("Visual command emitted an invalid result object")
    if (
        type(report["schema"]) is not int
        or report["schema"] != 1
        or report["result"] != "passed"
        or report["candidate_commit"] != plan["candidate_commit"]
        or report["candidate_tree"] != plan["candidate_tree"]
    ):
        raise LifecycleError("Visual result does not pass for this candidate")
    expected_baseline = {
        "version": plan["baseline"]["version"],
        "manifest_sha256": plan["baseline"]["manifest_sha256"],
        "source_commit": plan["baseline"]["source_commit"],
    }
    if report["baseline"] != expected_baseline:
        raise LifecycleError("Visual result references a different baseline")
    if report["verification_config_sha256"] != plan["verification_config_sha256"]:
        raise LifecycleError("Visual result references a different configuration")
    if report["environment"] != plan["policy"]["environment"]:
        raise LifecycleError("Visual result does not use the configured environment")

    scenarios = report["scenarios"]
    expected_scenarios = plan["policy"]["required_scenarios"]
    if not isinstance(scenarios, list) or len(scenarios) != len(expected_scenarios):
        raise LifecycleError("Visual result is missing required route scenarios")
    actual_by_id: dict[str, dict[str, Any]] = {}
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            raise LifecycleError("Visual result contains a malformed scenario")
        scenario_fields = {
            "id",
            "route",
            "identity",
            "business_state",
            "baseline_path",
            "screenshot_passed",
            "layout",
        }
        if set(scenario) != scenario_fields or not isinstance(scenario["id"], str):
            raise LifecycleError("Visual result contains a malformed scenario")
        if scenario["id"] in actual_by_id:
            raise LifecycleError("Visual result contains duplicate scenarios")
        actual_by_id[scenario["id"]] = scenario
    for expected in expected_scenarios:
        actual = actual_by_id.get(expected["id"])
        if actual is None or any(
            actual[field] != expected[field]
            for field in ("route", "identity", "business_state", "baseline_path")
        ):
            raise LifecycleError(
                f"Visual result does not cover required scenario {expected['id']}"
            )
        if expected["baseline_path"] not in plan["baseline"]["files"]:
            raise LifecycleError(
                f"Required baseline is not approved: {expected['baseline_path']}"
            )
        layout = actual["layout"]
        if (
            actual["screenshot_passed"] is not True
            or not isinstance(layout, dict)
            or set(layout)
            != {"no_clipping", "no_overflow", "required_elements_visible"}
            or any(layout[field] is not True for field in layout)
        ):
            raise LifecycleError(
                f"Visual or layout assertion failed for {expected['id']}"
            )


def run_visual_verification(
    root: Path,
    config: LifecycleConfig,
    candidate: str,
    tree: str,
) -> dict[str, Any]:
    try:
        plan = _inspect_candidate(root, config, candidate, tree)
    except LifecycleError as error:
        return {
            "status": "failed",
            "candidate_commit": candidate,
            "candidate_tree": tree,
            "error": str(error),
        }
    if plan["status"] in ("not_applicable", "baseline_update"):
        return plan

    policy = plan["policy"]
    command = run_command(root, policy["command"])
    record = {**plan, "command": command}
    if command["exit_code"] != 0:
        detail = command["stderr"].strip()
        record.update(
            status="failed",
            error=(
                f"Configured visual verification command failed "
                f"(exit code {command['exit_code']})"
                + (f": {detail}" if detail else "")
            ),
        )
        return record
    try:
        report = json.loads(command["stdout"])
        _validate_report(report, plan)
    except (json.JSONDecodeError, LifecycleError) as error:
        record.update(status="failed", error=str(error))
        return record
    record.update(status="passed", report=report)
    return record


def validate_visual_evidence(
    root: Path,
    config: LifecycleConfig,
    candidate: str,
    tree: str,
    record: Any,
) -> None:
    if not isinstance(record, dict):
        raise LifecycleError("Readiness evidence is missing visual verification")
    base_commit = record.get("base_commit")
    if not isinstance(base_commit, str) or not re.fullmatch(
        r"[0-9a-f]{40}|[0-9a-f]{64}", base_commit
    ):
        raise LifecycleError("Visual evidence has an invalid base commit")
    plan = _inspect_candidate(
        root,
        config,
        candidate,
        tree,
        base_commit_override=base_commit,
    )
    if plan["status"] in ("not_applicable", "baseline_update"):
        for key, value in plan.items():
            if record.get(key) != value:
                raise LifecycleError(
                    f"Visual evidence does not match current {key}"
                )
        return
    if record.get("status") != "passed":
        raise LifecycleError("Visual verification did not pass")
    for key, value in plan.items():
        if key == "status":
            continue
        if record.get(key) != value:
            raise LifecycleError(f"Visual evidence does not match current {key}")
    command = record.get("command")
    if (
        not isinstance(command, dict)
        or command.get("argv") != plan["policy"]["command"]
        or type(command.get("exit_code")) is not int
        or command["exit_code"] != 0
        or not isinstance(command.get("stdout"), str)
        or not isinstance(command.get("stderr"), str)
        or not isinstance(command.get("started_at"), str)
        or not isinstance(command.get("ended_at"), str)
        or type(command.get("duration_seconds")) not in (int, float)
        or command["duration_seconds"] < 0
    ):
        raise LifecycleError("Visual evidence contains a failed or skipped command")
    try:
        report = json.loads(command["stdout"])
    except json.JSONDecodeError as error:
        raise LifecycleError("Visual command result is not valid JSON") from error
    if record.get("report") != report:
        raise LifecycleError("Visual report and command output do not match")
    _validate_report(report, plan)
