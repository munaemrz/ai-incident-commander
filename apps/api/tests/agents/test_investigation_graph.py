"""End-to-end tests of the LangGraph investigation graph against the
seeded demo scenario — no real LLM, no database, no Docker. These are the
tests that actually exercise the full "agents reason, tools execute" loop:
Triage plans, investigators collect real Evidence through the Phase-2 tool
layer, Root Cause correlates it, Remediation proposes an action.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from aic.agents.factory import build_demo_deps
from aic.agents.graph import run_investigation
from aic.audit.service import InMemoryAuditSink
from aic.core.config import Settings
from aic.core.enums import IncidentSeverity, InvestigationStatus
from aic.domain.incident import Incident

ANCHOR = datetime(2026, 8, 23, 12, 0, tzinfo=UTC)


def _incident(**overrides: object) -> Incident:
    defaults: dict[str, object] = dict(
        title="Checkout latency spike",
        description="Customers report slow/failing checkout",
        severity=IncidentSeverity.SEV2,
        affected_services=["checkout-service"],
        created_by="alice@example.com",
    )
    defaults.update(overrides)
    return Incident.model_validate(defaults)


@pytest.fixture
def audit_sink() -> InMemoryAuditSink:
    return InMemoryAuditSink()


@pytest.fixture
def settings() -> Settings:
    return Settings(environment="test")


class TestSingleServiceInvestigation:
    async def test_converges_on_the_correct_service_with_evidence_backed_hypothesis(
        self, audit_sink: InMemoryAuditSink, settings: Settings
    ) -> None:

        deps = build_demo_deps(audit_sink=audit_sink, settings=settings, anchor=ANCHOR)
        state = await run_investigation(_incident(), deps)

        assert state.status == InvestigationStatus.COMPLETED
        assert state.evidence  # real evidence, collected through the tool layer
        assert len(state.hypotheses) == 1

        top = state.hypotheses[0]
        assert top.implicated_service == "checkout-service"
        assert top.confidence >= 0.6
        # Every cited id must resolve to real evidence actually in state —
        # never a fabricated id (ADR-0004).
        known_ids = {e.id for e in state.evidence}
        assert set(top.evidence_ids).issubset(known_ids)

    async def test_recommends_a_remediation_action_independent_of_severity(
        self, audit_sink: InMemoryAuditSink, settings: Settings
    ) -> None:

        deps = build_demo_deps(audit_sink=audit_sink, settings=settings, anchor=ANCHOR)
        # SEV4 (low severity) — risk must still come from the action, not
        # from severity, per the design commitment captured in the build
        # journal.
        state = await run_investigation(_incident(severity=IncidentSeverity.SEV4), deps)

        assert len(state.recommended_actions) == 1
        action = state.recommended_actions[0]
        assert action.target_service == "checkout-service"
        assert action.risk.value == "high"  # the action's own risk, not derived from SEV4

    async def test_every_tool_call_is_audited(
        self, audit_sink: InMemoryAuditSink, settings: Settings
    ) -> None:

        deps = build_demo_deps(audit_sink=audit_sink, settings=settings, anchor=ANCHOR)
        state = await run_investigation(_incident(), deps)

        assert len(audit_sink.events) == len(state.tool_results)
        assert all(e.event_type in ("tool.invoked", "tool.failed") for e in audit_sink.events)


class TestMultiServiceInvestigation:
    async def test_every_ranked_hypothesis_carries_its_own_evidence(
        self, audit_sink: InMemoryAuditSink, settings: Settings
    ) -> None:
        """The commitment from external feedback: rank #2 must be just as
        independently checkable as rank #1, not a footnote inside it."""

        deps = build_demo_deps(audit_sink=audit_sink, settings=settings, anchor=ANCHOR)
        state = await run_investigation(
            _incident(affected_services=["checkout-service", "api-gateway"]), deps
        )

        assert len(state.hypotheses) >= 2
        known_ids = {e.id for e in state.evidence}
        for hypothesis in state.hypotheses:
            assert hypothesis.evidence_ids, f"{hypothesis.title} cites no evidence"
            assert set(hypothesis.evidence_ids).issubset(known_ids)

        # Ranked, and the runner-up explicitly contradicted by the primary's
        # own evidence rather than silently omitted.
        assert state.hypotheses[0].confidence > state.hypotheses[1].confidence
        assert state.hypotheses[1].contradicting_evidence


class TestInsufficientEvidence:
    async def test_uninvolved_service_terminates_with_no_hypotheses(
        self, audit_sink: InMemoryAuditSink, settings: Settings
    ) -> None:
        """Section 21: the correct answer for an incident with no real
        signal is "insufficient evidence," not a hallucinated cause."""

        settings = settings.model_copy(update={"max_investigation_iterations": 2})
        deps = build_demo_deps(audit_sink=audit_sink, settings=settings, anchor=ANCHOR)
        state = await run_investigation(
            _incident(
                title="Routine check",
                affected_services=["payment-service"],
                severity=IncidentSeverity.SEV4,
            ),
            deps,
        )

        assert state.status == InvestigationStatus.INSUFFICIENT_EVIDENCE
        assert state.hypotheses == []
        assert state.recommended_actions == []
        # The iteration cap actually fired — this didn't loop forever.
        assert state.iteration_count == 2

    async def test_widens_the_time_window_on_each_retry(
        self, audit_sink: InMemoryAuditSink, settings: Settings
    ) -> None:

        settings = settings.model_copy(update={"max_investigation_iterations": 2})
        deps = build_demo_deps(audit_sink=audit_sink, settings=settings, anchor=ANCHOR)
        state = await run_investigation(_incident(affected_services=["payment-service"]), deps)

        supervisor_summaries = [
            a.summary
            for a in state.agent_history
            if a.agent.value == "supervisor" and "Widened" in a.summary
        ]
        assert supervisor_summaries, "expected at least one widened-window retry"
