"""Logs, Metrics, Trace, and Deployment agents. Each is a thin, mostly
deterministic tool-calling loop over `state.affected_services` — the
"reasoning" they contribute is a one-line LLM-generated summary of what
they found (`InvestigatorFinding`), not a decision about what to query.
Correlating across signal types is the Root Cause agent's job.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from aic.agents.deps import AgentDeps
from aic.agents.nodes.common import tool_result_to_record, usage_to_token_usage
from aic.agents.prompts.investigator import build_investigator_summary_prompt
from aic.agents.schemas import InvestigatorFinding
from aic.core.enums import AgentName
from aic.core.exceptions import LLMMalformedOutputError, LLMTimeoutError
from aic.core.logging import get_logger
from aic.domain.evidence import Evidence
from aic.domain.investigation_state import AgentActivityRecord, InvestigationState

logger = get_logger(__name__)

# Fixed metric set the Metrics agent checks per service. A real deployment
# would derive this from what's actually exported per service; a fixed set
# is the honest v1 — see docs/build-journal for the roadmap note.
METRIC_NAMES = (
    "http_request_duration_p99_ms",
    "http_error_rate_pct",
    "db_connection_pool_active",
    "db_connection_pool_wait_ms",
)

ToolCallFn = Callable[[AgentDeps, InvestigationState, str], Awaitable[list[tuple[Any, str]]]]


def _budget_exhausted(state: InvestigationState, deps: AgentDeps) -> bool:
    return len(state.tool_results) >= deps.settings.max_tool_calls_per_investigation


async def _run_investigator(
    state: InvestigationState,
    deps: AgentDeps,
    *,
    agent: AgentName,
    call_per_service: ToolCallFn,
) -> dict[str, Any]:
    started = datetime.now(UTC)

    if agent not in (state.investigation_plan.branches if state.investigation_plan else []):
        return {
            "agent_history": [
                AgentActivityRecord(
                    agent=agent,
                    status="completed",
                    started_at=started,
                    completed_at=datetime.now(UTC),
                    summary="Not dispatched — not part of the investigation plan.",
                )
            ]
        }

    all_evidence: list[Evidence] = []
    tool_records = []
    for service in state.affected_services:
        if _budget_exhausted(state, deps):
            logger.warning("investigator.budget_exhausted", agent=agent.value)
            break
        results = await call_per_service(deps, state, service)
        for result, tool_name in results:
            tool_records.append(tool_result_to_record(result, agent, tool_name))
            all_evidence.extend(result.evidence)

    system, prompt = build_investigator_summary_prompt(agent, all_evidence)
    summary = f"Collected {len(all_evidence)} evidence item(s)."
    usage = None
    try:
        finding, usage = await deps.llm.generate_structured(
            prompt, InvestigatorFinding, system=system, context={"evidence": all_evidence}
        )
        summary = finding.summary
    except (LLMTimeoutError, LLMMalformedOutputError) as exc:
        logger.error("investigator.summary_llm_failed", agent=agent.value, error=str(exc))
        # A failed summary doesn't invalidate the evidence already
        # collected — the investigation continues with a generic summary
        # rather than losing this agent's findings entirely.

    activity = AgentActivityRecord(
        agent=agent,
        status="completed",
        started_at=started,
        completed_at=datetime.now(UTC),
        summary=summary,
    )

    update: dict[str, Any] = {
        "evidence": all_evidence,
        "tool_results": tool_records,
        "agent_history": [activity],
    }
    if usage:
        update["token_usage"] = usage_to_token_usage(usage)
    return update


async def logs_node(state: InvestigationState, deps: AgentDeps) -> dict[str, Any]:
    async def call(
        deps: AgentDeps, state: InvestigationState, service: str
    ) -> list[tuple[Any, str]]:
        result = await deps.tool_registry.execute(
            agent=AgentName.LOGS,
            tool_name="search_logs",
            arguments={
                "service": service,
                "start": state.time_window.start,
                "end": state.time_window.end,
            },
            incident_id=state.incident_id,
            investigation_id=state.investigation_id,
        )
        return [(result, "search_logs")]

    return await _run_investigator(state, deps, agent=AgentName.LOGS, call_per_service=call)


async def metrics_node(state: InvestigationState, deps: AgentDeps) -> dict[str, Any]:
    async def call(
        deps: AgentDeps, state: InvestigationState, service: str
    ) -> list[tuple[Any, str]]:
        results = []
        for metric_name in METRIC_NAMES:
            if _budget_exhausted(state, deps):
                break
            result = await deps.tool_registry.execute(
                agent=AgentName.METRICS,
                tool_name="query_metrics",
                arguments={
                    "metric_name": metric_name,
                    "service": service,
                    "start": state.time_window.start,
                    "end": state.time_window.end,
                },
                incident_id=state.incident_id,
                investigation_id=state.investigation_id,
            )
            results.append((result, "query_metrics"))
        return results

    return await _run_investigator(state, deps, agent=AgentName.METRICS, call_per_service=call)


async def trace_node(state: InvestigationState, deps: AgentDeps) -> dict[str, Any]:
    async def call(
        deps: AgentDeps, state: InvestigationState, service: str
    ) -> list[tuple[Any, str]]:
        result = await deps.tool_registry.execute(
            agent=AgentName.TRACE,
            tool_name="inspect_trace",
            arguments={
                "service": service,
                "start": state.time_window.start,
                "end": state.time_window.end,
            },
            incident_id=state.incident_id,
            investigation_id=state.investigation_id,
        )
        return [(result, "inspect_trace")]

    return await _run_investigator(state, deps, agent=AgentName.TRACE, call_per_service=call)


async def deployment_node(state: InvestigationState, deps: AgentDeps) -> dict[str, Any]:
    started = datetime.now(UTC)

    if AgentName.DEPLOYMENT not in (
        state.investigation_plan.branches if state.investigation_plan else []
    ):
        return {
            "agent_history": [
                AgentActivityRecord(
                    agent=AgentName.DEPLOYMENT,
                    status="completed",
                    started_at=started,
                    completed_at=datetime.now(UTC),
                    summary="Not dispatched — not part of the investigation plan.",
                )
            ]
        }

    # Deliberately not filtered to affected_services: a deployment to a
    # service nobody has flagged yet could be the actual cause.
    result = await deps.tool_registry.execute(
        agent=AgentName.DEPLOYMENT,
        tool_name="get_deployments",
        arguments={"start": state.time_window.start, "end": state.time_window.end},
        incident_id=state.incident_id,
        investigation_id=state.investigation_id,
    )

    system, prompt = build_investigator_summary_prompt(AgentName.DEPLOYMENT, result.evidence)
    summary = f"Found {len(result.evidence)} deployment(s) in the window."
    usage = None
    try:
        finding, usage = await deps.llm.generate_structured(
            prompt, InvestigatorFinding, system=system, context={"evidence": result.evidence}
        )
        summary = finding.summary
    except (LLMTimeoutError, LLMMalformedOutputError) as exc:
        logger.error(
            "investigator.summary_llm_failed", agent=AgentName.DEPLOYMENT.value, error=str(exc)
        )

    update: dict[str, Any] = {
        "evidence": result.evidence,
        "tool_results": [tool_result_to_record(result, AgentName.DEPLOYMENT, "get_deployments")],
        "agent_history": [
            AgentActivityRecord(
                agent=AgentName.DEPLOYMENT,
                status="completed",
                started_at=started,
                completed_at=datetime.now(UTC),
                summary=summary,
            )
        ],
    }
    if usage:
        update["token_usage"] = usage_to_token_usage(usage)
    return update
