"""Wires the demo providers into a `ToolRegistry` with the least-privilege
permission matrix described in section 3.D of the project brief: each agent
gets only the tools its investigation role needs. Swapping demo providers
for real ones later means changing only this function's provider
construction — the tool/permission wiring is unaffected.
"""

from __future__ import annotations

from datetime import datetime

from aic.audit.service import AuditSink
from aic.core.enums import AgentName
from aic.tools.catalog import (
    GetDeploymentsTool,
    GetServiceTopologyTool,
    InspectTraceTool,
    QueryMetricsTool,
    RetrieveRunbookTool,
    SearchLogsTool,
)
from aic.tools.demo.providers import (
    DemoDeploymentProvider,
    DemoLogProvider,
    DemoMetricsProvider,
    DemoRunbookProvider,
    DemoTraceProvider,
)
from aic.tools.registry import ToolRegistry


def build_demo_registry(*, audit_sink: AuditSink, anchor: datetime | None = None) -> ToolRegistry:
    registry = ToolRegistry(audit_sink=audit_sink)

    deployment_provider = DemoDeploymentProvider(anchor=anchor)

    registry.register(
        SearchLogsTool(DemoLogProvider(anchor=anchor)),
        allowed_agents={AgentName.LOGS},
    )
    registry.register(
        QueryMetricsTool(DemoMetricsProvider(anchor=anchor)),
        allowed_agents={AgentName.METRICS},
    )
    registry.register(
        InspectTraceTool(DemoTraceProvider(anchor=anchor)),
        allowed_agents={AgentName.TRACE},
    )
    registry.register(
        GetDeploymentsTool(deployment_provider),
        allowed_agents={AgentName.DEPLOYMENT},
    )
    registry.register(
        GetServiceTopologyTool(deployment_provider),
        allowed_agents={AgentName.TRIAGE, AgentName.DEPLOYMENT},
    )
    registry.register(
        RetrieveRunbookTool(DemoRunbookProvider()),
        allowed_agents={AgentName.ROOT_CAUSE},
    )

    return registry
