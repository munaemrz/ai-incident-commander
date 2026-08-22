"""Tests for the tool layer's contract: least-privilege permission
enforcement, timeout handling, the raise-vs-result failure split, and audit
emission — see ADR-0006."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import BaseModel

from aic.audit.service import InMemoryAuditSink
from aic.core.enums import AgentName
from aic.core.exceptions import (
    ProviderUnavailableError,
    ToolNotFoundError,
    ToolPermissionError,
    ToolValidationError,
)
from aic.domain.evidence import Evidence
from aic.tools.base import Tool, ToolContext
from aic.tools.factory import build_demo_registry
from aic.tools.registry import ToolRegistry


class _EchoInput(BaseModel):
    value: str


class _EchoTool(Tool):
    name = "echo"
    description = "Returns one piece of evidence containing the input value."
    input_model = _EchoInput

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        assert isinstance(params, _EchoInput)
        return [
            Evidence(
                incident_id=context.incident_id,
                source_type="log",
                source_name="echo",
                timestamp=datetime.now(UTC),
                summary=params.value,
                raw_reference="echo",
                collected_by=context.agent.value,
                tool_call_id=context.tool_call_id,
            )
        ]


class _HangingTool(Tool):
    name = "hang"
    description = "Never returns within any reasonable timeout."
    input_model = _EchoInput

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        await asyncio.sleep(10)
        return []


class _UnavailableTool(Tool):
    name = "unavailable"
    description = "Always raises ProviderUnavailableError."
    input_model = _EchoInput

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        raise ProviderUnavailableError("demo-provider", "connection refused")


class _BuggyTool(Tool):
    name = "buggy"
    description = "Raises an unexpected exception."
    input_model = _EchoInput

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        raise RuntimeError("boom")


@pytest.fixture
def audit_sink() -> InMemoryAuditSink:
    return InMemoryAuditSink()


@pytest.fixture
def registry(audit_sink: InMemoryAuditSink) -> ToolRegistry:
    registry = ToolRegistry(audit_sink=audit_sink, default_timeout_seconds=0.2)
    registry.register(_EchoTool(), allowed_agents={AgentName.LOGS})
    registry.register(_HangingTool(), allowed_agents={AgentName.LOGS})
    registry.register(_UnavailableTool(), allowed_agents={AgentName.LOGS})
    registry.register(_BuggyTool(), allowed_agents={AgentName.LOGS})
    return registry


INCIDENT_ID = uuid4()


class TestToolRegistryExecute:
    async def test_successful_call_returns_evidence_and_audits(
        self, registry: ToolRegistry, audit_sink: InMemoryAuditSink
    ) -> None:
        result = await registry.execute(
            agent=AgentName.LOGS,
            tool_name="echo",
            arguments={"value": "hello"},
            incident_id=INCIDENT_ID,
        )

        assert result.status == "success"
        assert result.error is None
        assert len(result.evidence) == 1
        assert result.evidence[0].summary == "hello"
        assert result.evidence[0].tool_call_id == result.tool_call_id

        assert len(audit_sink.events) == 1
        assert audit_sink.events[0].event_type == "tool.invoked"
        assert audit_sink.events[0].details["status"] == "success"

    async def test_unknown_tool_raises(self, registry: ToolRegistry) -> None:
        with pytest.raises(ToolNotFoundError):
            await registry.execute(
                agent=AgentName.LOGS,
                tool_name="does_not_exist",
                arguments={},
                incident_id=INCIDENT_ID,
            )

    async def test_disallowed_agent_raises_permission_error(self, registry: ToolRegistry) -> None:
        with pytest.raises(ToolPermissionError):
            await registry.execute(
                agent=AgentName.METRICS,  # only LOGS is allowed to call "echo"
                tool_name="echo",
                arguments={"value": "hello"},
                incident_id=INCIDENT_ID,
            )

    async def test_invalid_arguments_raise_validation_error(self, registry: ToolRegistry) -> None:
        with pytest.raises(ToolValidationError):
            await registry.execute(
                agent=AgentName.LOGS,
                tool_name="echo",
                arguments={"wrong_field": 123},
                incident_id=INCIDENT_ID,
            )

    async def test_timeout_becomes_a_result_not_an_exception(
        self, registry: ToolRegistry, audit_sink: InMemoryAuditSink
    ) -> None:
        result = await registry.execute(
            agent=AgentName.LOGS,
            tool_name="hang",
            arguments={"value": "x"},
            incident_id=INCIDENT_ID,
        )
        assert result.status == "timeout"
        assert result.evidence == []
        assert audit_sink.events[-1].event_type == "tool.failed"

    async def test_provider_unavailable_becomes_a_result_not_an_exception(
        self, registry: ToolRegistry
    ) -> None:
        result = await registry.execute(
            agent=AgentName.LOGS,
            tool_name="unavailable",
            arguments={"value": "x"},
            incident_id=INCIDENT_ID,
        )
        assert result.status == "error"
        assert "connection refused" in (result.error or "")

    async def test_unexpected_exception_does_not_crash_the_caller(
        self, registry: ToolRegistry
    ) -> None:
        """A tool must never be able to take down the investigation that
        called it — even a bug in a tool implementation becomes a result."""
        result = await registry.execute(
            agent=AgentName.LOGS,
            tool_name="buggy",
            arguments={"value": "x"},
            incident_id=INCIDENT_ID,
        )
        assert result.status == "error"
        assert "boom" in (result.error or "")

    async def test_every_outcome_is_audited(
        self, registry: ToolRegistry, audit_sink: InMemoryAuditSink
    ) -> None:
        for tool_name in ("echo", "hang", "unavailable", "buggy"):
            await registry.execute(
                agent=AgentName.LOGS,
                tool_name=tool_name,
                arguments={"value": "x"},
                incident_id=INCIDENT_ID,
            )
        assert len(audit_sink.events) == 4


class TestDemoRegistryPermissions:
    """The actual least-privilege matrix wired in aic.tools.factory."""

    @pytest.fixture
    def demo_registry(self, audit_sink: InMemoryAuditSink) -> ToolRegistry:
        return build_demo_registry(audit_sink=audit_sink)

    async def test_logs_agent_can_search_logs(self, demo_registry: ToolRegistry) -> None:
        now = datetime.now(UTC)
        result = await demo_registry.execute(
            agent=AgentName.LOGS,
            tool_name="search_logs",
            arguments={
                "service": "checkout-service",
                "start": now - timedelta(hours=1),
                "end": now,
            },
            incident_id=INCIDENT_ID,
        )
        assert result.status == "success"

    async def test_metrics_agent_cannot_search_logs(self, demo_registry: ToolRegistry) -> None:
        now = datetime.now(UTC)
        with pytest.raises(ToolPermissionError):
            await demo_registry.execute(
                agent=AgentName.METRICS,
                tool_name="search_logs",
                arguments={
                    "service": "checkout-service",
                    "start": now - timedelta(hours=1),
                    "end": now,
                },
                incident_id=INCIDENT_ID,
            )

    async def test_supervisor_has_no_tool_access(self, demo_registry: ToolRegistry) -> None:
        """The Supervisor routes; it never calls investigation tools
        directly (section 3.D — least privilege)."""
        for tool_name in demo_registry.tool_names():
            with pytest.raises(ToolPermissionError):
                await demo_registry.execute(
                    agent=AgentName.SUPERVISOR,
                    tool_name=tool_name,
                    arguments={},
                    incident_id=INCIDENT_ID,
                )
