from __future__ import annotations

import hashlib
import math
import re
from typing import Any

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_. /:+-]{0,127}$")
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


def _name(value: object) -> str | None:
    return value if isinstance(value, str) and _NAME.fullmatch(value) else None


def _identifier(value: object) -> str | None:
    return value if isinstance(value, str) and _IDENTIFIER.fullmatch(value) else None


def _fields(source: dict[str, Any], names: tuple[str, ...]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in names:
        value = source.get(key)
        if type(value) is float and not math.isfinite(value):
            raise ValueError(f"session event field {key} must be finite")
        if type(value) in (int, float, bool) or value is None:
            if key in source:
                result[key] = value
        elif isinstance(value, str) and _name(value) is not None:
            result[key] = value
    return result


def normalize_copilot_event(event: object, session_id: str) -> dict[str, Any] | None:
    if not isinstance(event, dict):
        raise TypeError("session event must be an object")
    kind = event.get("type")
    supported = {
        "session.start",
        "session.auto_mode_resolved",
        "session.usage_record",
        "tool.execution_start",
        "tool.execution_complete",
        "subagent.started",
        "subagent.configured",
        "subagent.completed",
    }
    if kind not in supported:
        return None
    event_id = _identifier(event.get("id"))
    timestamp = _name(event.get("timestamp"))
    data = event.get("data")
    if event_id is None or timestamp is None or not isinstance(data, dict):
        raise ValueError("session event is missing its identity, timestamp, or data")
    fields: dict[str, Any]
    if kind == "session.start":
        source_id = _identifier(data.get("sessionId"))
        if source_id != session_id:
            raise ValueError(
                "session start identity does not match the selected source"
            )
        fields = _fields(
            data,
            (
                "sessionId",
                "version",
                "producer",
                "copilotVersion",
                "startTime",
                "selectedModel",
                "autoTier",
                "contextTier",
            ),
        )
    elif kind == "session.auto_mode_resolved":
        fields = _fields(data, ("chosenModel", "autoTier", "routingMethod", "fallback"))
    elif kind == "session.usage_record":
        usage = data.get("usage")
        if not isinstance(usage, dict):
            raise ValueError("usage event is missing its usage record")
        fields = _fields(
            usage,
            (
                "model",
                "inputTokens",
                "outputTokens",
                "cacheReadTokens",
                "cacheWriteTokens",
                "reasoningTokens",
                "duration",
                "cost",
            ),
        )
        accounting = usage.get("accounting")
        if isinstance(accounting, dict):
            account_fields = _fields(accounting, ("sourceSessionId", "sequence"))
            usage_id = accounting.get("usageId")
            if isinstance(usage_id, str) and 0 < len(usage_id) <= 4096:
                account_fields["usageId"] = (
                    "sha256:" + hashlib.sha256(usage_id.encode("utf-8")).hexdigest()
                )
            fields["accounting"] = account_fields
        copilot_usage = usage.get("copilotUsage")
        if isinstance(copilot_usage, dict):
            fields["copilotUsage"] = _fields(copilot_usage, ("totalNanoAiu",))
    elif kind.startswith("tool.execution_"):
        fields = _fields(data, ("toolCallId", "toolName", "turnId", "model", "success"))
        arguments = data.get("arguments")
        if kind == "tool.execution_start" and isinstance(arguments, dict):
            if data.get("toolName") == "skill":
                name = _identifier(arguments.get("skill"))
                if name:
                    fields["skill"] = name
            if data.get("toolName") == "task":
                name = _name(arguments.get("agent_type"))
                if name:
                    fields["agent_type"] = name
            if data.get("toolName") == "view":
                path = arguments.get("path")
                if isinstance(path, str):
                    lowered = path.lower()
                    category = (
                        "instruction"
                        if lowered.endswith("copilot-instructions.md")
                        else "skill"
                        if "/skills/" in lowered or lowered.endswith("/skill.md")
                        else "decision"
                        if "/decisions/" in lowered or "/adr/" in lowered
                        else None
                    )
                    if category:
                        fields["knowledge"] = {
                            "category": category,
                            "path_sha256": hashlib.sha256(
                                path.encode("utf-8")
                            ).hexdigest(),
                        }
    else:
        fields = _fields(
            data,
            (
                "agentName",
                "model",
                "modelSelectionSource",
                "firstDispatchedModel",
                "executionMode",
                "durationMs",
                "totalTokens",
                "totalToolCalls",
            ),
        )
        agent_id = _identifier(event.get("agentId"))
        if agent_id:
            fields["agentId"] = agent_id
    return {
        "kind": kind,
        "source_event_id": event_id,
        "source_session_id": session_id,
        "timestamp": timestamp,
        "fields": fields,
    }
