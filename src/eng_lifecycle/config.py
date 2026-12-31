from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any


class LifecycleError(RuntimeError):
    pass


@dataclass(frozen=True)
class Check:
    argv: list[str]
    authorization: str | None = None


def _validated_repository_paths(paths: Any, setting: str) -> list[str]:
    if not isinstance(paths, list):
        raise LifecycleError(f"{setting} must be an array")
    validated: list[str] = []
    seen: set[str] = set()
    for path in paths:
        if (
            not isinstance(path, str)
            or not path
            or path.strip() != path
            or "\x00" in path
            or "\\" in path
        ):
            raise LifecycleError(
                f"{setting} entries must be non-empty repository-relative paths"
            )
        posix_path = PurePosixPath(path)
        if (
            posix_path.is_absolute()
            or PureWindowsPath(path).drive
            or str(posix_path) != path
            or any(part in ("", ".", "..", ".git") for part in posix_path.parts)
        ):
            raise LifecycleError(
                f"{setting} entries must be normalized paths inside the repository"
            )
        if path in seen:
            raise LifecycleError(f"{setting} entries must be unique")
        seen.add(path)
        validated.append(path)
    return validated


class LifecycleConfig:
    def __init__(self, root: Path, raw: dict[str, Any]) -> None:
        self.root = root
        self.raw = raw

    @property
    def base(self) -> str:
        return str(self.raw["base"])

    @property
    def feature_prefix(self) -> str:
        return str(self.raw["feature_prefix"])

    @property
    def merge_strategy(self) -> str:
        return str(self.raw["merge_strategy"])

    @property
    def focused_fingerprint_ignored_inputs(self) -> list[str]:
        gate = self.raw.get("focused_verification_gate")
        if not isinstance(gate, dict):
            return []
        paths = gate.get("fingerprint_ignored_inputs", [])
        return _validated_repository_paths(
            paths, "focused_verification_gate.fingerprint_ignored_inputs"
        )

    @property
    def visual_verification_gate(self) -> dict[str, Any] | None:
        gate = self.raw.get("visual_verification_gate")
        if gate is None:
            return None
        required = {
            "ui_paths",
            "baseline_paths",
            "baseline_manifest",
            "configuration_paths",
            "environment",
            "required_scenarios",
            "commands",
        }
        if not isinstance(gate, dict) or set(gate) != required:
            raise LifecycleError(
                "visual_verification_gate must contain exactly "
                + ", ".join(sorted(required))
            )
        ui_paths = _validated_repository_paths(
            gate["ui_paths"], "visual_verification_gate.ui_paths"
        )
        baseline_paths = _validated_repository_paths(
            gate["baseline_paths"], "visual_verification_gate.baseline_paths"
        )
        configuration_paths = _validated_repository_paths(
            gate["configuration_paths"],
            "visual_verification_gate.configuration_paths",
        )
        if not ui_paths or not baseline_paths or not configuration_paths:
            raise LifecycleError("visual_verification_gate paths must not be empty")
        if any(
            ui == baseline
            or ui.startswith(baseline + "/")
            or baseline.startswith(ui + "/")
            for ui in ui_paths
            for baseline in baseline_paths
        ):
            raise LifecycleError(
                "visual_verification_gate UI and baseline paths must be disjoint"
            )
        baseline_manifest = _validated_repository_paths(
            [gate["baseline_manifest"]],
            "visual_verification_gate.baseline_manifest",
        )[0]
        if not any(
            baseline_manifest == path or baseline_manifest.startswith(path + "/")
            for path in baseline_paths
        ):
            raise LifecycleError(
                "visual_verification_gate.baseline_manifest must be inside "
                "baseline_paths"
            )

        environment = gate["environment"]
        environment_fields = {
            "browser",
            "browser_version",
            "viewport",
            "locale",
            "timezone",
            "color_scheme",
            "device_scale_factor",
            "reduced_motion",
            "fixture_set",
            "font_files",
        }
        if not isinstance(environment, dict) or set(environment) != environment_fields:
            raise LifecycleError(
                "visual_verification_gate.environment must define the stable "
                "browser, viewport, locale, timezone, color scheme, device "
                "scale, reduced motion, fixture set, and font files"
            )
        for field in (
            "browser",
            "browser_version",
            "locale",
            "timezone",
            "color_scheme",
            "reduced_motion",
        ):
            value = environment[field]
            if not isinstance(value, str) or not value.strip():
                raise LifecycleError(
                    f"visual_verification_gate.environment.{field} "
                    "must be a non-empty string"
                )
        viewport = environment["viewport"]
        if (
            not isinstance(viewport, dict)
            or set(viewport) != {"width", "height"}
            or type(viewport["width"]) is not int
            or type(viewport["height"]) is not int
            or viewport["width"] < 1
            or viewport["height"] < 1
        ):
            raise LifecycleError(
                "visual_verification_gate.environment.viewport must contain "
                "positive integer width and height"
            )
        scale = environment["device_scale_factor"]
        if type(scale) not in (int, float) or scale <= 0:
            raise LifecycleError(
                "visual_verification_gate.environment.device_scale_factor "
                "must be positive"
            )
        fixture_set = _validated_repository_paths(
            [environment["fixture_set"]],
            "visual_verification_gate.environment.fixture_set",
        )[0]
        font_files = _validated_repository_paths(
            environment["font_files"],
            "visual_verification_gate.environment.font_files",
        )
        if not font_files:
            raise LifecycleError(
                "visual_verification_gate.environment.font_files must not be empty"
            )
        for path in [fixture_set, *font_files]:
            if not any(
                path == configured or path.startswith(configured + "/")
                for configured in configuration_paths
            ):
                raise LifecycleError(
                    f"visual configuration paths must fingerprint {path}"
                )

        scenarios = gate["required_scenarios"]
        if not isinstance(scenarios, list) or not scenarios:
            raise LifecycleError(
                "visual_verification_gate.required_scenarios must not be empty"
            )
        scenario_ids: set[str] = set()
        normalized_scenarios = []
        for scenario in scenarios:
            fields = {"id", "route", "identity", "business_state", "baseline_path"}
            if not isinstance(scenario, dict) or set(scenario) != fields:
                raise LifecycleError(
                    "Each visual required scenario must define id, route, identity, "
                    "business_state, and baseline_path"
                )
            for field in ("id", "route", "identity", "business_state"):
                value = scenario[field]
                if not isinstance(value, str) or not value.strip():
                    raise LifecycleError(
                        f"Visual scenario {field} must be a non-empty string"
                    )
            if not scenario["route"].startswith("/"):
                raise LifecycleError("Visual scenario routes must be application paths")
            if scenario["id"] in scenario_ids:
                raise LifecycleError("Visual scenario ids must be unique")
            scenario_ids.add(scenario["id"])
            baseline_path = _validated_repository_paths(
                [scenario["baseline_path"]],
                "visual_verification_gate.required_scenarios.baseline_path",
            )[0]
            if not any(
                baseline_path == path or baseline_path.startswith(path + "/")
                for path in baseline_paths
            ):
                raise LifecycleError(
                    "Visual scenario baselines must be inside baseline_paths"
                )
            normalized_scenarios.append({**scenario, "baseline_path": baseline_path})

        commands = self.gate_commands("visual_verification_gate")
        if len(commands) != 1 or commands[0].authorization is not None:
            raise LifecycleError(
                "visual_verification_gate requires exactly one non-authorized "
                "command that emits its structured result as JSON"
            )
        return {
            "ui_paths": ui_paths,
            "baseline_paths": baseline_paths,
            "baseline_manifest": baseline_manifest,
            "configuration_paths": configuration_paths,
            "environment": environment,
            "required_scenarios": normalized_scenarios,
            "command": commands[0].argv,
        }

    @property
    def readiness_reuse_context(self) -> dict[str, Any] | None:
        gate = self.raw.get("readiness_gate")
        context = gate.get("reuse_context") if isinstance(gate, dict) else None
        if context is None:
            return None
        required = {"deterministic", "inputs", "environment", "python", "distributions"}
        if not isinstance(context, dict) or set(context) != required:
            raise LifecycleError(
                "readiness_gate.reuse_context must contain exactly "
                "deterministic, inputs, environment, python, and distributions"
            )
        if type(context["deterministic"]) is not bool:
            raise LifecycleError(
                "readiness_gate.reuse_context.deterministic must be a boolean"
            )
        inputs = _validated_repository_paths(
            context["inputs"], "readiness_gate.reuse_context.inputs"
        )
        environment = context["environment"]
        if not isinstance(environment, list) or not all(
            isinstance(name, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
            for name in environment
        ):
            raise LifecycleError(
                "readiness_gate.reuse_context.environment must contain "
                "environment variable names"
            )
        if len(set(environment)) != len(environment):
            raise LifecycleError(
                "readiness_gate.reuse_context.environment entries must be unique"
            )
        sensitive_markers = (
            "AUTH",
            "CREDENTIAL",
            "PASSWORD",
            "PRIVATE",
            "SECRET",
            "TOKEN",
        )
        if any(
            marker in name.upper()
            for name in environment
            for marker in sensitive_markers
        ):
            raise LifecycleError(
                "readiness_gate.reuse_context.environment may not include "
                "secret-bearing variable names"
            )
        python = context["python"]
        if (
            not isinstance(python, str)
            or not python
            or python.strip() != python
            or "\x00" in python
            or "/" in python
            or "\\" in python
        ):
            raise LifecycleError(
                "readiness_gate.reuse_context.python must be an executable name"
            )
        distributions = context["distributions"]
        if not isinstance(distributions, list) or not all(
            isinstance(name, str)
            and name
            and name.strip() == name
            and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?", name)
            for name in distributions
        ):
            raise LifecycleError(
                "readiness_gate.reuse_context.distributions must contain "
                "distribution names"
            )
        normalized_distributions = {
            re.sub(r"[-_.]+", "-", name).lower() for name in distributions
        }
        if len(normalized_distributions) != len(distributions):
            raise LifecycleError(
                "readiness_gate.reuse_context.distributions entries must be unique"
            )
        return {
            "deterministic": context["deterministic"],
            "inputs": inputs,
            "environment": list(environment),
            "python": python,
            "distributions": list(distributions),
        }

    @property
    def protected_branches(self) -> dict[str, list[str]]:
        section = self.raw.get("branch_protection")
        branches = section.get("branches") if isinstance(section, dict) else None
        if not isinstance(branches, dict):
            checks = self.raw.get("required_ci", [])
            return {self.base: list(checks)}
        return {name: list(checks) for name, checks in branches.items()}

    @property
    def branch_protection_exception(self) -> str | None:
        section = self.raw.get("branch_protection")
        if not isinstance(section, dict):
            return None
        exception = section.get("exception")
        return exception if isinstance(exception, str) else None

    def gate_commands(self, gate: str) -> list[Check]:
        section = self.raw.get(gate)
        if not isinstance(section, dict):
            raise LifecycleError(f"Configuration gate '{gate}' must be an object")
        commands = section.get("commands")
        if not isinstance(commands, list):
            raise LifecycleError(
                f"Configuration gate '{gate}.commands' must be an array"
            )
        if gate in ("readiness_gate", "focused_verification_gate") and not commands:
            raise LifecycleError(f"{gate} must contain at least one required check")
        parsed: list[Check] = []
        for item in commands:
            authorization = None
            if isinstance(item, dict):
                if set(item) != {"argv", "authorization"}:
                    raise LifecycleError(f"Invalid authorized check in {gate}")
                authorization = item["authorization"]
                if not isinstance(
                    authorization, str
                ) or authorization not in self.raw.get("special_authorization", []):
                    raise LifecycleError(f"Unknown special authorization in {gate}")
                item = item["argv"]
            if isinstance(item, str):
                try:
                    argv = shlex.split(item)
                except ValueError as error:
                    raise LifecycleError(
                        f"Invalid command in {gate}: {error}"
                    ) from error
            elif isinstance(item, list) and all(isinstance(arg, str) for arg in item):
                argv = item
            else:
                raise LifecycleError(
                    f"Configuration gate '{gate}.commands' entries must be "
                    "strings, string arrays, or authorized checks"
                )
            if not argv or not argv[0].strip() or any("\x00" in arg for arg in argv):
                raise LifecycleError(f"Empty or invalid command in {gate}")
            parsed.append(Check(argv, authorization))
        return parsed

    def policy_bytes(self) -> bytes:
        canonical = json.dumps(
            self.raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return canonical


def load_config(root: Path, content: str | None = None) -> LifecycleConfig:
    root = root.resolve()
    config_path = root / ".github" / "lifecycle.json"
    if content is None:
        if not config_path.is_file():
            raise LifecycleError(
                f"Missing repository lifecycle configuration: {config_path}"
            )
        content = config_path.read_text(encoding="utf-8")
    try:
        raw = json.loads(content)
    except json.JSONDecodeError as error:
        raise LifecycleError(f"Invalid JSON in {config_path}: {error}") from error
    if not isinstance(raw, dict):
        raise LifecycleError("Lifecycle configuration must be a JSON object")

    for key in ("schema", "base", "feature_prefix", "merge_strategy"):
        if key not in raw:
            raise LifecycleError(f"Missing lifecycle configuration field: {key}")
    if type(raw["schema"]) is not int or raw["schema"] != 1:
        raise LifecycleError(
            f"Unsupported lifecycle configuration schema: {raw['schema']}"
        )
    if not isinstance(raw["base"], str) or not raw["base"]:
        raise LifecycleError("base must be a non-empty string")
    if not isinstance(raw["feature_prefix"], str) or not raw["feature_prefix"]:
        raise LifecycleError("feature_prefix must be a non-empty string")
    if raw["merge_strategy"] not in ("merge", "squash", "rebase"):
        raise LifecycleError("merge_strategy must be merge, squash, or rebase")
    for gate in ("commit_gate", "readiness_gate", "integration_gate"):
        if gate not in raw:
            raise LifecycleError(f"Missing lifecycle configuration gate: {gate}")

    if "required_ci" in raw:
        if not isinstance(raw["required_ci"], list) or not all(
            isinstance(name, str) and name for name in raw["required_ci"]
        ):
            raise LifecycleError("required_ci must be an array of names")
    if "required_review" in raw and type(raw["required_review"]) is not bool:
        raise LifecycleError("required_review must be a boolean")
    if "branch_protection" in raw:
        section = raw["branch_protection"]
        if not isinstance(section, dict) or set(section) - {"branches", "exception"}:
            raise LifecycleError(
                "branch_protection must contain only branches and exception"
            )
        branches = section.get("branches")
        if branches is not None:
            if not isinstance(branches, dict) or not branches:
                raise LifecycleError(
                    "branch_protection.branches must be a non-empty object"
                )
            for name, checks in branches.items():
                if name not in ("main", "master", "develop"):
                    raise LifecycleError(
                        "branch_protection branch names must be main, master, or develop"
                    )
                if (
                    not isinstance(checks, list)
                    or not all(
                        isinstance(check, str) and check.strip() == check and check
                        for check in checks
                    )
                    or len(set(checks)) != len(checks)
                ):
                    raise LifecycleError(
                        f"branch_protection checks for {name} must be unique names"
                    )
            if raw["base"] not in branches:
                raise LifecycleError(
                    "branch_protection.branches must include the configured base"
                )
            if branches[raw["base"]] != raw.get("required_ci", []):
                raise LifecycleError(
                    "branch_protection checks for the base must match required_ci"
                )
        exception = section.get("exception")
        if exception is not None and exception != "github-free-private":
            raise LifecycleError(
                "branch_protection.exception must be github-free-private"
            )
        if branches is None and exception is None:
            raise LifecycleError(
                "branch_protection must define branches or an explicit exception"
            )
    if "special_authorization" in raw:
        if not isinstance(raw["special_authorization"], list) or not all(
            isinstance(name, str) and name for name in raw["special_authorization"]
        ):
            raise LifecycleError("special_authorization must be an array of names")
    config = LifecycleConfig(root, raw)
    config.gate_commands("commit_gate")
    config.gate_commands("readiness_gate")
    config.gate_commands("integration_gate")
    if "formatting_gate" in raw:
        formatting_checks = config.gate_commands("formatting_gate")
        if not formatting_checks:
            raise LifecycleError("formatting_gate must contain at least one command")
        if any(check.authorization is not None for check in formatting_checks):
            raise LifecycleError(
                "formatting_gate commands cannot require authorization"
            )
    config.readiness_reuse_context
    if "focused_verification_gate" in raw:
        config.gate_commands("focused_verification_gate")
        config.focused_fingerprint_ignored_inputs
    if "visual_verification_gate" in raw:
        config.visual_verification_gate
    return config
