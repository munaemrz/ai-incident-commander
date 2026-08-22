"""ToolRegistry: the single point every tool call passes through.

Owns three things no individual `Tool` should have to reimplement:
least-privilege permission checks (which `AgentName` may call which tool),
timeout enforcement, and audit emission. An agent (Phase 3) never holds a
`Tool` reference directly — only a `ToolRegistry` and its own `AgentName`.
"""

from __future__ import annotations

import asyncio
import time
from typing import Literal
from uuid import UUID, uuid4

from pydantic import ValidationError

from aic.audit.service import AuditSink
from aic.core.enums import ActorType, AgentName
from aic.core.exceptions import (
    ProviderUnavailableError,
    ToolNotFoundError,
    ToolPermissionError,
    ToolValidationError,
)
from aic.core.logging import get_logger
from aic.domain.audit import AuditEvent, AuditEventType
from aic.domain.evidence import Evidence
from aic.tools.base import Tool, ToolContext, ToolResult

logger = get_logger(__name__)

DEFAULT_TOOL_TIMEOUT_SECONDS = 10.0


class ToolRegistry:
    def __init__(
        self,
        *,
        audit_sink: AuditSink,
        default_timeout_seconds: float = DEFAULT_TOOL_TIMEOUT_SECONDS,
    ) -> None:
        self._tools: dict[str, Tool] = {}
        self._permissions: dict[str, set[AgentName]] = {}
        self._audit_sink = audit_sink
        self._default_timeout_seconds = default_timeout_seconds

    def register(self, tool: Tool, *, allowed_agents: set[AgentName]) -> None:
        """`allowed_agents` is required, not optional-with-a-permissive-
        default — least privilege (section 3.D of the brief) means a tool
        registered without an explicit allowlist is callable by no one,
        not everyone."""
        self._tools[tool.name] = tool
        self._permissions[tool.name] = allowed_agents

    def tool_names(self) -> list[str]:
        return sorted(self._tools)

    async def execute(
        self,
        *,
        agent: AgentName,
        tool_name: str,
        arguments: dict[str, object],
        incident_id: UUID,
        investigation_id: UUID | None = None,
        timeout_seconds: float | None = None,
    ) -> ToolResult:
        """Runs one tool call.

        Raises (caller/agent-logic error — never a normal outcome):
          - `ToolNotFoundError` if `tool_name` isn't registered
          - `ToolPermissionError` if `agent` isn't in the tool's allowlist
          - `ToolValidationError` if `arguments` fail the tool's input schema

        Returns a `ToolResult` (never raises) for outcomes that are a normal
        part of operating this system — a slow or unavailable backend:
          - `status="timeout"` if the call exceeds its timeout
          - `status="error"` if the provider raised `ProviderUnavailableError`
            (or anything else — a tool must not be able to crash the
            investigation that called it)
        """
        tool = self._tools.get(tool_name)
        if tool is None:
            raise ToolNotFoundError(tool_name)

        if agent not in self._permissions[tool_name]:
            raise ToolPermissionError(agent.value, tool_name)

        try:
            params = tool.input_model.model_validate(arguments)
        except ValidationError as exc:
            raise ToolValidationError(tool_name, str(exc)) from exc

        tool_call_id = uuid4()
        context = ToolContext(
            tool_call_id=tool_call_id,
            agent=agent,
            incident_id=incident_id,
            investigation_id=investigation_id,
        )

        started = time.monotonic()
        timeout = timeout_seconds or self._default_timeout_seconds
        status: Literal["success", "error", "timeout"]
        error: str | None = None
        evidence: list[Evidence] = []

        try:
            evidence = await asyncio.wait_for(tool.call(params, context), timeout=timeout)
            status = "success"
        except TimeoutError:
            status = "timeout"
            error = f"{tool_name} did not respond within {timeout}s"
        except ProviderUnavailableError as exc:
            status = "error"
            error = str(exc)
        except Exception as exc:  # noqa: BLE001 — a tool must never crash its caller
            status = "error"
            error = f"{type(exc).__name__}: {exc}"
            logger.error("tool.unexpected_error", tool=tool_name, agent=agent.value, error=error)

        duration_ms = (time.monotonic() - started) * 1000

        await self._audit_sink.record(
            AuditEvent(
                incident_id=incident_id,
                actor_type=ActorType.AGENT,
                actor_id=agent.value,
                event_type=(
                    AuditEventType.TOOL_INVOKED
                    if status == "success"
                    else AuditEventType.TOOL_FAILED
                ),
                resource_type="tool",
                resource_id=tool_name,
                details={
                    "tool_call_id": str(tool_call_id),
                    "status": status,
                    "duration_ms": round(duration_ms, 2),
                    "evidence_count": len(evidence),
                    **({"error": error} if error else {}),
                },
            )
        )

        return ToolResult(
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            agent=agent,
            status=status,
            duration_ms=duration_ms,
            evidence=evidence,
            error=error,
        )
