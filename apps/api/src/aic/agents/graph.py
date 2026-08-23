"""Builds and runs the investigation graph. See ADR-0002.

    START -> triage -> supervisor -> {logs, metrics, trace, deployment}*
                                            |  (fan-out on investigation_plan.branches,
                                            |   fan-in via reducer-annotated state fields)
                                            v
                                       aggregate -> root_cause -> remediation -> END
                                                          |
                                                          +-> supervisor (loop back, bounded by
                                                          |    max_investigation_iterations)
                                                          +-> insufficient_evidence -> END

`*` a subset, decided per run — see `_route_after_supervisor`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from aic.agents.deps import AgentDeps
from aic.agents.nodes.aggregate import aggregate_node
from aic.agents.nodes.investigators import deployment_node, logs_node, metrics_node, trace_node
from aic.agents.nodes.remediation import remediation_node
from aic.agents.nodes.root_cause import root_cause_node
from aic.agents.nodes.supervisor import ALL_INVESTIGATOR_BRANCHES, supervisor_node
from aic.agents.nodes.terminal import insufficient_evidence_node
from aic.agents.nodes.triage import triage_node
from aic.core.enums import AgentName, InvestigationStatus
from aic.domain.incident import Incident, TimeWindow
from aic.domain.investigation_state import InvestigationState

# Headroom above any reasonable `max_investigation_iterations`: each
# investigation "round" visits ~7 nodes (supervisor + up to 4 investigators
# + aggregate + root_cause), and LangGraph's own recursion_limit is a
# backup safety net — our iteration cap (checked in `_route_after_root_cause`)
# is meant to fire first.
_RECURSION_LIMIT = 200

_BRANCH_NODE_NAMES = {
    AgentName.LOGS: "logs",
    AgentName.METRICS: "metrics",
    AgentName.TRACE: "trace",
    AgentName.DEPLOYMENT: "deployment",
}


def _route_after_supervisor(state: InvestigationState) -> list[str]:
    branches = (
        state.investigation_plan.branches if state.investigation_plan else ALL_INVESTIGATOR_BRANCHES
    )
    selected = [_BRANCH_NODE_NAMES[b] for b in branches if b in _BRANCH_NODE_NAMES]
    return selected or ["aggregate"]


def build_investigation_graph(deps: AgentDeps) -> CompiledStateGraph:  # type: ignore[type-arg]
    graph: StateGraph = StateGraph(InvestigationState)  # type: ignore[type-arg]

    graph.add_node("triage", partial(triage_node, deps=deps))
    graph.add_node("supervisor", partial(supervisor_node, deps=deps))
    graph.add_node("logs", partial(logs_node, deps=deps))
    graph.add_node("metrics", partial(metrics_node, deps=deps))
    graph.add_node("trace", partial(trace_node, deps=deps))
    graph.add_node("deployment", partial(deployment_node, deps=deps))
    graph.add_node("aggregate", aggregate_node)
    graph.add_node("root_cause", partial(root_cause_node, deps=deps))
    graph.add_node("remediation", partial(remediation_node, deps=deps))
    graph.add_node("insufficient_evidence", insufficient_evidence_node)

    graph.add_edge(START, "triage")
    graph.add_edge("triage", "supervisor")

    graph.add_conditional_edges(
        "supervisor",
        _route_after_supervisor,
        {
            "logs": "logs",
            "metrics": "metrics",
            "trace": "trace",
            "deployment": "deployment",
            "aggregate": "aggregate",
        },
    )
    for branch_node in ("logs", "metrics", "trace", "deployment"):
        graph.add_edge(branch_node, "aggregate")
    graph.add_edge("aggregate", "root_cause")

    def route_after_root_cause(state: InvestigationState) -> str:
        if state.hypotheses:
            return "remediation"
        if (
            state.additional_evidence_requested
            and state.iteration_count < deps.settings.max_investigation_iterations
        ):
            return "supervisor"
        return "insufficient_evidence"

    graph.add_conditional_edges(
        "root_cause",
        route_after_root_cause,
        {
            "remediation": "remediation",
            "supervisor": "supervisor",
            "insufficient_evidence": "insufficient_evidence",
        },
    )

    graph.add_edge("remediation", END)
    graph.add_edge("insufficient_evidence", END)

    return graph.compile()


def build_initial_state(
    incident: Incident,
    *,
    now: datetime | None = None,
    default_window_minutes: int = 30,
) -> InvestigationState:
    now = now or datetime.now(UTC)
    time_window = incident.time_window or TimeWindow(
        start=now - timedelta(minutes=default_window_minutes), end=now
    )
    return InvestigationState(
        incident_id=incident.id,
        incident_title=incident.title,
        incident_description=incident.description,
        status=InvestigationStatus.RUNNING,
        severity=incident.severity,
        time_window=time_window,
        affected_services=list(incident.affected_services),
    )


async def run_investigation(incident: Incident, deps: AgentDeps) -> InvestigationState:
    graph = build_investigation_graph(deps)
    initial_state = build_initial_state(incident, now=deps.now())
    result: dict[str, Any] = await graph.ainvoke(
        initial_state, config={"recursion_limit": _RECURSION_LIMIT}
    )
    return InvestigationState.model_validate(result)
