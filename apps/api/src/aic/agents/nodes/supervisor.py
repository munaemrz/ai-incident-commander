"""Supervisor: routes the investigation. Doesn't call any tool itself (see
aic.tools.factory — it has no tool permissions at all) and doesn't reason
via the LLM; it only decides which investigator branches run next, based on
Triage's plan on the first pass, or a widened re-investigation after the
Root Cause agent asked for more evidence."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from aic.agents.deps import AgentDeps
from aic.core.enums import AgentName
from aic.domain.investigation_state import (
    AgentActivityRecord,
    InvestigationPlan,
    InvestigationState,
)

ALL_INVESTIGATOR_BRANCHES = [
    AgentName.LOGS,
    AgentName.METRICS,
    AgentName.TRACE,
    AgentName.DEPLOYMENT,
]

# How many minutes to widen the time window by on each re-investigation
# pass — see TimeWindow.widened.
WIDEN_MINUTES = 15


async def supervisor_node(state: InvestigationState, deps: AgentDeps) -> dict[str, Any]:
    started = datetime.now(UTC)
    update: dict[str, Any] = {"iteration_count": state.iteration_count + 1}

    if state.additional_evidence_requested:
        widened = state.time_window.widened(WIDEN_MINUTES)
        update["time_window"] = widened
        update["investigation_plan"] = InvestigationPlan(
            branches=ALL_INVESTIGATOR_BRANCHES,
            rationale="Re-investigating with a widened time window after insufficient evidence.",
        )
        update["additional_evidence_requested"] = False
        update["agent_history"] = [
            AgentActivityRecord(
                agent=AgentName.SUPERVISOR,
                status="completed",
                started_at=started,
                completed_at=datetime.now(UTC),
                summary=(
                    f"Widened window to {widened.start.isoformat()}..{widened.end.isoformat()} "
                    "and re-dispatched all investigators."
                ),
            )
        ]

    return update
