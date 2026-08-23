"""Remediation agent: proposes at most one action from the top-ranked
hypothesis. Never executes anything — see ADR-0003 (once written, Phase 5)
and `aic.domain.remediation`. `risk` comes from the proposal itself, never
from `state.severity` — see the build-journal entry explaining why that
separation is deliberate, not an oversight.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from aic.agents.deps import AgentDeps
from aic.agents.nodes.common import usage_to_token_usage
from aic.agents.prompts.remediation import build_remediation_prompt
from aic.agents.schemas import RemediationProposal
from aic.core.enums import AgentName, InvestigationStatus
from aic.core.exceptions import LLMMalformedOutputError, LLMTimeoutError
from aic.core.logging import get_logger
from aic.domain.investigation_state import AgentActivityRecord, InvestigationState
from aic.domain.remediation import RemediationAction

logger = get_logger(__name__)


async def remediation_node(state: InvestigationState, deps: AgentDeps) -> dict[str, Any]:
    started = datetime.now(UTC)

    if not state.hypotheses:
        return {
            "status": InvestigationStatus.COMPLETED,
            "agent_history": [
                AgentActivityRecord(
                    agent=AgentName.REMEDIATION,
                    status="completed",
                    started_at=started,
                    completed_at=datetime.now(UTC),
                    summary="No hypotheses to act on.",
                )
            ],
        }

    top = state.hypotheses[0]
    system, prompt = build_remediation_prompt(top)

    try:
        result, usage = await deps.llm.generate_structured(
            prompt, RemediationProposal, system=system, context={"hypothesis": top}
        )
    except (LLMTimeoutError, LLMMalformedOutputError) as exc:
        logger.error("remediation.llm_failed", error=str(exc))
        return {
            "status": InvestigationStatus.COMPLETED,
            "errors": [f"remediation: {exc}"],
            "agent_history": [
                AgentActivityRecord(
                    agent=AgentName.REMEDIATION,
                    status="failed",
                    started_at=started,
                    completed_at=datetime.now(UTC),
                    summary="Proposal failed — investigation still completes with its hypotheses.",
                    error=str(exc),
                )
            ],
        }

    recommended: list[RemediationAction] = []
    if (
        result.should_recommend_action
        and result.action_type
        and result.target_service
        and result.risk
    ):
        recommended.append(
            RemediationAction(
                incident_id=state.incident_id,
                hypothesis_id=top.id,
                action_type=result.action_type,
                target_service=result.target_service,
                reason=result.reason,
                risk=result.risk,
                supporting_evidence_ids=top.evidence_ids,
            )
        )

    activity = AgentActivityRecord(
        agent=AgentName.REMEDIATION,
        status="completed",
        started_at=started,
        completed_at=datetime.now(UTC),
        summary=result.reason or "No action recommended.",
    )

    return {
        "status": InvestigationStatus.COMPLETED,
        "recommended_actions": recommended,
        "agent_history": [activity],
        "token_usage": usage_to_token_usage(usage),
    }
