"""Wires a demo-ready `AgentDeps`: the Phase 2 demo tool registry plus a
`MockLLMProvider` registered with this scenario's reasoning heuristics
(`aic.agents.demo_reasoning`). This is what `run_investigation` needs to
actually investigate the seeded incident end-to-end without any paid API
access — see ADR-0007.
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
from aic.llm.mock import MockLLMProvider
from aic.tools.factory import build_demo_registry


def build_demo_deps(
    *, audit_sink: AuditSink, settings: Settings, anchor: datetime | None = None
) -> AgentDeps:
    llm = MockLLMProvider(
        handlers={
            TriageResult: mock_triage,
            InvestigatorFinding: mock_investigator_finding,
            RootCauseAnalysisResult: mock_root_cause,
            RemediationProposal: mock_remediation,
        }
    )
    registry = build_demo_registry(audit_sink=audit_sink, anchor=anchor)

    # Pin the graph's own clock (triage's time-window construction) to the
    # exact same instant the demo providers use — otherwise triage computes
    # "now" for real while providers serve data relative to a fixed
    # historical anchor, and the two windows never overlap.
    fixed_anchor = anchor.astimezone(UTC) if anchor else None

    def clock() -> datetime:
        return fixed_anchor or datetime.now(UTC)

    return AgentDeps(tool_registry=registry, llm=llm, settings=settings, now=clock)
