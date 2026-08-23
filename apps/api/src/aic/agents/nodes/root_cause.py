"""Root Cause agent: correlates all collected evidence into ranked
hypotheses. Every returned hypothesis must independently satisfy
`RootCauseHypothesis`'s evidence-grounding validator (ADR-0004) — an LLM
citing an evidence id that doesn't exist in `state.evidence` gets that
hypothesis dropped, not silently trusted. See the build-journal entry on
why *every* hypothesis, not just the top one, must survive this node with
its own real evidence.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from aic.agents.deps import AgentDeps
from aic.agents.nodes.common import usage_to_token_usage
from aic.agents.prompts.root_cause import build_root_cause_prompt
from aic.agents.schemas import RootCauseAnalysisResult
from aic.core.enums import AgentName
from aic.core.exceptions import LLMMalformedOutputError, LLMTimeoutError
from aic.core.logging import get_logger
from aic.domain.hypothesis import RootCauseHypothesis
from aic.domain.investigation_state import AgentActivityRecord, InvestigationState

logger = get_logger(__name__)


async def root_cause_node(state: InvestigationState, deps: AgentDeps) -> dict[str, Any]:
    started = datetime.now(UTC)
    system, prompt = build_root_cause_prompt(state.evidence)

    try:
        result, usage = await deps.llm.generate_structured(
            prompt, RootCauseAnalysisResult, system=system, context={"evidence": state.evidence}
        )
    except (LLMTimeoutError, LLMMalformedOutputError) as exc:
        logger.error("root_cause.llm_failed", error=str(exc))
        return {
            "additional_evidence_requested": True,
            "errors": [f"root_cause: {exc}"],
            "agent_history": [
                AgentActivityRecord(
                    agent=AgentName.ROOT_CAUSE,
                    status="failed",
                    started_at=started,
                    completed_at=datetime.now(UTC),
                    summary="Analysis failed; requesting another investigation pass.",
                    error=str(exc),
                )
            ],
        }

    known_evidence_ids = {e.id for e in state.evidence}
    hypotheses: list[RootCauseHypothesis] = []
    for draft in result.hypotheses:
        cited = [eid for eid in draft.evidence_ids if eid in known_evidence_ids]
        if not cited:
            # The domain model would reject an empty evidence_ids list
            # anyway (ADR-0004) — dropping here rather than letting the
            # ValidationError propagate keeps one malformed hypothesis from
            # failing the whole node.
            logger.warning("root_cause.dropped_hypothesis_no_valid_evidence", title=draft.title)
            continue
        contradicting = [
            eid for eid in draft.contradicting_evidence_ids if eid in known_evidence_ids
        ]
        hypotheses.append(
            RootCauseHypothesis(
                incident_id=state.incident_id,
                title=draft.title,
                description=draft.description,
                confidence=draft.confidence,
                implicated_service=draft.implicated_service,
                evidence_ids=cited,
                supporting_reasoning=draft.supporting_reasoning,
                contradicting_evidence=contradicting,
                generated_by=AgentName.ROOT_CAUSE.value,
            )
        )
    hypotheses.sort(key=lambda h: h.confidence, reverse=True)

    activity = AgentActivityRecord(
        agent=AgentName.ROOT_CAUSE,
        status="completed",
        started_at=started,
        completed_at=datetime.now(UTC),
        summary=result.rationale,
    )

    update: dict[str, Any] = {
        "hypotheses": hypotheses,
        "agent_history": [activity],
        "additional_evidence_requested": not hypotheses,
    }
    update["token_usage"] = usage_to_token_usage(usage)
    return update
