"""The shared, strongly-typed state threaded through the LangGraph
investigation graph (see aic.agents.graph).

This is the single most important data contract in the system: every agent
reads a slice of it and returns a partial update, never a free-form dict.
List fields that concurrent branches (Logs/Metrics/Trace/Deployment agents
running in parallel) each append to are `Annotated` with a reducer
(`operator.add`) so LangGraph merges branch outputs instead of one branch
clobbering another's writes — see ADR-002 for why the graph fans investigation
branches out concurrently in the first place.
"""

from __future__ import annotations

import operator
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from aic.core.enums import AgentName, IncidentSeverity, InvestigationStatus
from aic.domain.evidence import Evidence
from aic.domain.hypothesis import RootCauseHypothesis
from aic.domain.incident import TimeWindow
from aic.domain.remediation import RemediationAction


class InvestigationPlan(BaseModel):
    """Produced by the Triage agent: which specialized agents should run,
    and why. The Supervisor reads this to decide which branches to fan out
    to; the Root Cause agent can request it be revised (see
    `AgentDirective`) if evidence turns out insufficient."""

    branches: list[AgentName] = Field(
        description="Investigation agents to dispatch, e.g. [LOGS, METRICS, DEPLOYMENT]"
    )
    rationale: str


class ToolCallRecord(BaseModel):
    """One tool invocation, independent of whether it succeeded. Mirrors
    aic.tools.base.ToolResult but is the durable, state-carried record of
    it (ToolResult is the transient in-process return value)."""

    id: UUID = Field(default_factory=uuid4)
    agent: AgentName
    tool_name: str
    arguments: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    status: Literal["success", "error", "timeout"]
    duration_ms: float
    evidence_ids: list[UUID] = Field(
        default_factory=list, description="Evidence this produced, if any"
    )
    error: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AgentActivityRecord(BaseModel):
    """A concise, structured summary of one agent's execution — this is what
    the API/UI/WebSocket stream exposes. Deliberately excludes raw prompts
    or model chain-of-thought (see section 13 of the project brief)."""

    agent: AgentName
    status: Literal["started", "completed", "failed"]
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    summary: str = Field(default="", description="One or two sentence, human-readable outcome")
    error: str | None = None


class TokenUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def __add__(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
        )


class InvestigationState(BaseModel):
    """LangGraph's state_schema for the investigation graph.

    Reducer fields (`Annotated[..., operator.add]`) accumulate across nodes;
    every other field is last-write-wins, which is safe because only one
    node at a time (Triage, Supervisor, Root Cause) ever writes to them —
    the concurrent branches only ever write to the reducer fields.
    """

    investigation_id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    incident_title: str
    incident_description: str = ""
    status: InvestigationStatus = InvestigationStatus.PENDING
    severity: IncidentSeverity

    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    time_window: TimeWindow
    affected_services: list[str] = Field(default_factory=list)

    investigation_plan: InvestigationPlan | None = None

    evidence: Annotated[list[Evidence], operator.add] = Field(default_factory=list)
    tool_results: Annotated[list[ToolCallRecord], operator.add] = Field(default_factory=list)
    agent_history: Annotated[list[AgentActivityRecord], operator.add] = Field(default_factory=list)
    errors: Annotated[list[str], operator.add] = Field(default_factory=list)

    hypotheses: list[RootCauseHypothesis] = Field(default_factory=list)
    recommended_actions: list[RemediationAction] = Field(default_factory=list)

    iteration_count: int = 0
    # Reducer-annotated like evidence/tool_results/agent_history: parallel
    # investigator branches each report their own delta in the same step,
    # and TokenUsage.__add__ makes operator.add sum them correctly. Nodes
    # must return their *own* usage here, never `state.token_usage + ...`
    # — the reducer does the accumulation, not the node.
    token_usage: Annotated[TokenUsage, operator.add] = Field(default_factory=TokenUsage)
    estimated_cost_usd: float = 0.0

    additional_evidence_requested: bool = Field(
        default=False,
        description="Set by the Root Cause agent to route back through the "
        "Supervisor for one more investigation pass; cleared each time it "
        "is consumed. Bounded by iteration_count vs "
        "settings.max_investigation_iterations.",
    )
