"""Wires an `AgentDeps` for running a real investigation: the Phase 2 demo
tool registry (no real telemetry backend exists yet — see ADR-0006's
consequences) plus an LLM provider selected from `Settings.llm_provider`.

This is the single place that builds investigation dependencies — both
`aic.orchestration.InvestigationRunner` (the real API) and the test suite
call this, specifically so there's exactly one path that knows how to wire
the demo-reasoning handlers into `MockLLMProvider`. An earlier version had
the runner build its own `AgentDeps` inline with a *bare*, unhandled
`MockLLMProvider` — it ran, but every LLM call failed with "no mock handler
registered," caught by the same graceful-degradation path built for a real
LLM outage (section 19) rather than by a test, since no test exercised the
runner's own wiring path. Collapsing both callers onto this one function is
the actual fix — not a check that would only catch it once, again.
"""

from __future__ import annotations

from datetime import UTC, datetime

from aic.agents.demo_reasoning import (
    mock_investigator_finding,
    mock_remediation,
    mock_root_cause,
    mock_triage,
)
from aic.agents.deps import AgentDeps
from aic.agents.schemas import (
    InvestigatorFinding,
    RemediationProposal,
    RootCauseAnalysisResult,
    TriageResult,
)
from aic.audit.service import AuditSink
from aic.core.config import Settings
from aic.llm.base import LLMProvider
from aic.llm.factory import get_llm_provider
from aic.llm.mock import MockLLMProvider
from aic.tools.factory import build_demo_registry


def _build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider != "mock":
        return get_llm_provider(settings)
    return MockLLMProvider(
        handlers={
            TriageResult: mock_triage,
            InvestigatorFinding: mock_investigator_finding,
            RootCauseAnalysisResult: mock_root_cause,
            RemediationProposal: mock_remediation,
        }
    )


def build_demo_deps(
    *, audit_sink: AuditSink, settings: Settings, anchor: datetime | None = None
) -> AgentDeps:
    registry = build_demo_registry(audit_sink=audit_sink, anchor=anchor)

    # Pin the graph's own clock (triage's time-window construction) to the
    # exact same instant the demo providers use — otherwise triage computes
    # "now" for real while providers serve data relative to a fixed
    # historical anchor, and the two windows never overlap.
    fixed_anchor = anchor.astimezone(UTC) if anchor else None

    def clock() -> datetime:
        return fixed_anchor or datetime.now(UTC)

    return AgentDeps(
        tool_registry=registry, llm=_build_llm_provider(settings), settings=settings, now=clock
    )
