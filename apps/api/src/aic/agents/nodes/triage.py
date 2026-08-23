"""Triage: the graph's entry point. Determines the investigation's time
window and which agents to dispatch. Uses `get_service_topology` (the one
tool TRIAGE is permitted to call — see aic.tools.factory) to ground its
plan in the real service graph rather than guessing at service names."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from aic.agents.deps import AgentDeps
from aic.agents.nodes.common import tool_result_to_record, usage_to_token_usage
from aic.agents.prompts.triage import build_triage_prompt
from aic.agents.schemas import TriageResult
from aic.core.enums import AgentName
from aic.core.exceptions import LLMMalformedOutputError, LLMTimeoutError
from aic.core.logging import get_logger
from aic.domain.incident import TimeWindow
from aic.domain.investigation_state import (
    AgentActivityRecord,
    InvestigationPlan,
    InvestigationState,
)

logger = get_logger(__name__)


async def triage_node(state: InvestigationState, deps: AgentDeps) -> dict[str, Any]:
    started = datetime.now(UTC)

    topology_result = await deps.tool_registry.execute(
        agent=AgentName.TRIAGE,
        tool_name="get_service_topology",
        arguments={},
        incident_id=state.incident_id,
        investigation_id=state.investigation_id,
    )
    known_services: list[str] = []
    topology_edges: list[tuple[str, str]] = []
    if topology_result.evidence:
        attrs = topology_result.evidence[0].attributes
        known_services = list(attrs.get("services", []))
        topology_edges = [(e["upstream"], e["downstream"]) for e in attrs.get("edges", [])]

    system, prompt = build_triage_prompt(
        title=state.incident_title,
        description=state.incident_description,
        severity=state.severity,
        reported_services=state.affected_services,
        known_services=known_services,
        topology_edges=topology_edges,
    )

    usage = None
    try:
        result, usage = await deps.llm.generate_structured(
            prompt,
            TriageResult,
            system=system,
            context={
                "reported_services": state.affected_services,
                "known_services": known_services,
            },
        )
    except (LLMTimeoutError, LLMMalformedOutputError) as exc:
        logger.error("triage.llm_failed", error=str(exc))
        # Triage failing is not recoverable — without a plan, nothing else
        # can run. Fall back to the broadest safe default rather than
        # aborting the investigation outright.
        result = TriageResult(
            affected_services=state.affected_services or known_services,
            time_window_minutes=20,
            branches=[AgentName.LOGS, AgentName.METRICS, AgentName.TRACE, AgentName.DEPLOYMENT],
            rationale=f"Fallback plan — triage LLM call failed: {exc}",
        )

    now = deps.now()
    time_window = TimeWindow(start=now - timedelta(minutes=result.time_window_minutes), end=now)

    activity = AgentActivityRecord(
        agent=AgentName.TRIAGE,
        status="completed",
        started_at=started,
        completed_at=datetime.now(UTC),
        summary=result.rationale,
    )

    update: dict[str, Any] = {
        "affected_services": result.affected_services,
        "time_window": time_window,
        "investigation_plan": InvestigationPlan(
            branches=result.branches, rationale=result.rationale
        ),
        "evidence": topology_result.evidence,
        "tool_results": [
            tool_result_to_record(topology_result, AgentName.TRIAGE, "get_service_topology")
        ],
        "agent_history": [activity],
    }
    if usage:
        update["token_usage"] = usage_to_token_usage(usage)
    return update
