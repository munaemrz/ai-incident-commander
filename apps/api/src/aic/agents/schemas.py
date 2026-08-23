"""LLM-facing structured response models — what `generate_structured` asks
for. Deliberately distinct from `aic.domain` models: these are the shape an
agent asks the model to fill in (loosely constrained, evidence ids as raw
UUIDs the agent still has to validate exist); domain models
(`RootCauseHypothesis`, `RemediationAction`, ...) are the shape the rest of
the system trusts, built by validating one of these against the evidence
that's actually in `InvestigationState`. An agent node never puts one of
these directly into state — see `aic.agents.nodes.root_cause` for the
validation step in between.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field

from aic.core.enums import ActionRisk, ActionType, AgentName


class TriageResult(BaseModel):
    affected_services: list[str] = Field(description="Services implicated by the incident report")
    time_window_minutes: int = Field(
        default=20, ge=5, le=180, description="Minutes of history to investigate, from now"
    )
    branches: list[AgentName] = Field(
        description="Which investigation agents to dispatch, e.g. [LOGS, METRICS, DEPLOYMENT]"
    )
    rationale: str


class InvestigatorFinding(BaseModel):
    """What an investigator agent (Logs/Metrics/Trace/Deployment) reports
    about its own run — becomes `AgentActivityRecord.summary`. Never
    contains raw chain-of-thought, only a concise, human-readable outcome."""

    summary: str = Field(max_length=300)


class HypothesisDraft(BaseModel):
    title: str = Field(max_length=200)
    description: str
    confidence: float = Field(ge=0.0, le=1.0)
    implicated_service: str
    evidence_ids: list[UUID] = Field(
        description="Must reference Evidence already present in the investigation"
    )
    supporting_reasoning: str
    contradicting_evidence_ids: list[UUID] = Field(default_factory=list)


class RootCauseAnalysisResult(BaseModel):
    """Every hypothesis seriously considered, ranked — not just the
    winner. See the build journal entry on why this must never collapse to
    a single summarized answer."""

    hypotheses: list[HypothesisDraft] = Field(default_factory=list)
    insufficient_evidence: bool
    rationale: str


class RemediationProposal(BaseModel):
    should_recommend_action: bool
    action_type: ActionType | None = None
    target_service: str | None = None
    reason: str = ""
    risk: ActionRisk | None = Field(
        default=None,
        description="Risk is a property of the action itself, never derived from incident severity",
    )
