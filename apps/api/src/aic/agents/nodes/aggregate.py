"""Evidence aggregation: the fan-in point after the investigator branches.
`InvestigationState`'s reducer-annotated fields (evidence, tool_results,
agent_history) already merge automatically when multiple parallel branches
converge here — this node's only job is to make that point observable."""

from __future__ import annotations

from typing import Any

from aic.core.logging import get_logger
from aic.domain.investigation_state import InvestigationState

logger = get_logger(__name__)


def aggregate_node(state: InvestigationState) -> dict[str, Any]:
    logger.info(
        "investigation.evidence_aggregated",
        investigation_id=str(state.investigation_id),
        evidence_count=len(state.evidence),
        agents_run=len(state.agent_history),
    )
    return {}
