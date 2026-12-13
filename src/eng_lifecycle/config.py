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
            isinstance(name, str)
            and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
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
        sensitive_markers = ("AUTH", "CREDENTIAL", "PASSWORD", "PRIVATE", "SECRET", "TOKEN")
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
            raise LifecycleError(f"Configuration gate '{gate}.commands' must be an array")
        if gate in ("readiness_gate", "focused_verification_gate") and not commands:
            raise LifecycleError(
                f"{gate} must contain at least one required check"
            )
        parsed: list[Check] = []
        for item in commands:
            authorization = None
            if isinstance(item, dict):
                if set(item) != {"argv", "authorization"}:
                    raise LifecycleError(f"Invalid authorized check in {gate}")
                authorization = item["authorization"]
                if (
                    not isinstance(authorization, str)
                    or authorization not in self.raw.get("special_authorization", [])
                ):
                    raise LifecycleError(f"Unknown special authorization in {gate}")
                item = item["argv"]
            if isinstance(item, str):
                try:
                    argv = shlex.split(item)
                except ValueError as error:
                    raise LifecycleError(f"Invalid command in {gate}: {error}") from error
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


def load_config(root: Path) -> LifecycleConfig:
    root = root.resolve()
    config_path = root / ".github" / "lifecycle.json"
    if not config_path.is_file():
        raise LifecycleError(
            f"Missing repository lifecycle configuration: {config_path}"
        )
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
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
            raise LifecycleError(
                f"Missing lifecycle configuration gate: {gate}"
            )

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
                raise LifecycleError("branch_protection.branches must be a non-empty object")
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
            isinstance(name, str) and name
            for name in raw["special_authorization"]
        ):
            raise LifecycleError(
                "special_authorization must be an array of names"
            )
    config = LifecycleConfig(root, raw)
    config.gate_commands("commit_gate")
    config.gate_commands("readiness_gate")
    config.gate_commands("integration_gate")
    config.readiness_reuse_context
    if "focused_verification_gate" in raw:
        config.gate_commands("focused_verification_gate")
        config.focused_fingerprint_ignored_inputs
    return config
