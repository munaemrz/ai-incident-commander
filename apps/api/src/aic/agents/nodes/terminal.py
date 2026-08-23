"""Terminal node for the "genuinely couldn't conclude" path — section 21 of
the project brief: this is a correct, valuable outcome, not a failure
mode, and it has to be reachable without the graph looping forever (see
`route_after_root_cause` in aic.agents.graph for the iteration cap this
path is reached through).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from aic.core.enums import AgentName, InvestigationStatus
from aic.domain.investigation_state import AgentActivityRecord, InvestigationState


def insufficient_evidence_node(state: InvestigationState) -> dict[str, Any]:
    return {
        "status": InvestigationStatus.INSUFFICIENT_EVIDENCE,
        "agent_history": [
            AgentActivityRecord(
                agent=AgentName.SUPERVISOR,
                status="completed",
                started_at=datetime.now(UTC),
                completed_at=datetime.now(UTC),
                summary=(
                    f"Investigation concluded after {state.iteration_count} pass(es) without "
                    "evidence supporting a reliable root-cause hypothesis."
                ),
            )
        ],
    }
