"""Section 19 of the project brief: LLM timeout and malformed structured
output must degrade gracefully — one agent's LLM call failing must not
crash the investigation. These tests wire a permanently-failing
`MockLLMProvider` into the real graph (real tools, real demo evidence) and
check the graph still reaches a clean terminal state instead of raising.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from aic.agents.deps import AgentDeps
from aic.agents.factory import build_demo_deps
from aic.agents.graph import run_investigation
from aic.audit.service import InMemoryAuditSink
from aic.core.config import Settings
from aic.core.enums import IncidentSeverity, InvestigationStatus
from aic.domain.incident import Incident
from aic.llm.mock import MockLLMProvider

ANCHOR = datetime(2026, 8, 23, 12, 0, tzinfo=UTC)


def _incident() -> Incident:
    return Incident(
        title="Checkout latency spike",
        description="Customers report slow checkout",
        severity=IncidentSeverity.SEV2,
        affected_services=["checkout-service"],
        created_by="alice@example.com",
    )


@pytest.fixture
def failing_deps() -> AgentDeps:
    settings = Settings(environment="test", max_investigation_iterations=2)
    demo_deps = build_demo_deps(audit_sink=InMemoryAuditSink(), settings=settings, anchor=ANCHOR)
    # Same tools, same clock — only the LLM is replaced with one that
    # always times out, so this exercises every node's failure path
    # against real tool-collected evidence.
    failing_llm = MockLLMProvider(raise_timeout=True)
    return AgentDeps(
        tool_registry=demo_deps.tool_registry,
        llm=failing_llm,
        settings=settings,
        now=demo_deps.now,
    )


class TestLLMTimeoutResilience:
    async def test_investigation_completes_without_raising(self, failing_deps: AgentDeps) -> None:
        # The real assertion is that this doesn't raise LLMTimeoutError —
        # every node must catch it and degrade, never let it propagate.
        state = await run_investigation(_incident(), failing_deps)
        assert state.status == InvestigationStatus.INSUFFICIENT_EVIDENCE

    async def test_triage_falls_back_to_a_safe_default_plan(self, failing_deps: AgentDeps) -> None:
        state = await run_investigation(_incident(), failing_deps)
        triage_activity = next(a for a in state.agent_history if a.agent.value == "triage")
        assert "fallback" in triage_activity.summary.lower()
        # The fallback plan still dispatches investigation — a failed
        # triage call doesn't mean zero evidence gets collected.
        assert state.investigation_plan is not None
        assert state.investigation_plan.branches

    async def test_tools_still_run_and_collect_real_evidence(self, failing_deps: AgentDeps) -> None:
        """Evidence collection goes through the tool layer, not the LLM —
        an LLM outage shouldn't stop tools from running."""
        state = await run_investigation(_incident(), failing_deps)
        assert state.evidence  # tool calls succeeded despite the LLM failing

    async def test_root_cause_requests_more_evidence_rather_than_crashing(
        self, failing_deps: AgentDeps
    ) -> None:
        state = await run_investigation(_incident(), failing_deps)
        root_cause_activities = [a for a in state.agent_history if a.agent.value == "root_cause"]
        assert root_cause_activities
        assert all(a.status == "failed" for a in root_cause_activities)
        assert all(a.error for a in root_cause_activities)
        # Bounded by the iteration cap — never loops forever.
        assert state.iteration_count == 2

    async def test_no_hypotheses_are_fabricated_when_reasoning_is_unavailable(
        self, failing_deps: AgentDeps
    ) -> None:
        state = await run_investigation(_incident(), failing_deps)
        assert state.hypotheses == []
        assert state.recommended_actions == []
