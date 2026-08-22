"""The concrete tool catalog: `search_logs`, `query_metrics`, `inspect_trace`,
`get_deployments`, `get_service_topology`, `retrieve_runbook` (section 7 of
the project brief). Each wraps exactly one `Provider` interface and turns its
response into `Evidence` — the translation from "provider's native shape" to
"the domain object hypotheses cite" happens here and nowhere else.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from pydantic import BaseModel, Field

from aic.core.enums import EvidenceSourceType
from aic.domain.evidence import Evidence
from aic.tools.base import Tool, ToolContext
from aic.tools.providers.base import (
    DeploymentProvider,
    DeploymentQuery,
    LogProvider,
    LogQuery,
    MetricQuery,
    MetricsProvider,
    RunbookProvider,
    RunbookQuery,
    TraceProvider,
    TraceQuery,
)


def _evidence(
    context: ToolContext,
    *,
    source_type: EvidenceSourceType,
    source_name: str,
    service: str | None,
    timestamp: datetime,
    summary: str,
    raw_reference: str,
    attributes: dict[str, object],
) -> Evidence:
    return Evidence(
        id=uuid4(),
        incident_id=context.incident_id,
        source_type=source_type,
        source_name=source_name,
        service=service,
        timestamp=timestamp,
        summary=summary,
        raw_reference=raw_reference,
        attributes=attributes,
        collected_by=context.agent.value,
        tool_call_id=context.tool_call_id,
    )


class SearchLogsInput(BaseModel):
    service: str
    start: datetime
    end: datetime
    text_filter: str | None = None
    limit: int = Field(default=50, ge=1, le=500)


class SearchLogsTool(Tool):
    name = "search_logs"
    description = "Search log entries for a service within a time window."
    input_model = SearchLogsInput

    def __init__(self, provider: LogProvider) -> None:
        self._provider = provider

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        assert isinstance(params, SearchLogsInput)
        entries = await self._provider.search(
            LogQuery(
                service=params.service,
                start=params.start,
                end=params.end,
                text_filter=params.text_filter,
                limit=params.limit,
            )
        )
        return [
            _evidence(
                context,
                source_type=EvidenceSourceType.LOG,
                source_name="demo-logs",
                service=entry.service,
                timestamp=entry.timestamp,
                summary=f"[{entry.level.upper()}] {entry.message}",
                raw_reference=f"service={entry.service} at {entry.timestamp.isoformat()}",
                attributes={"level": entry.level, **entry.attributes},
            )
            for entry in entries
        ]


class QueryMetricsInput(BaseModel):
    metric_name: str
    service: str
    start: datetime
    end: datetime
    step_seconds: int = Field(default=60, ge=1)


class QueryMetricsTool(Tool):
    name = "query_metrics"
    description = "Query a named metric's time series for a service within a time window."
    input_model = QueryMetricsInput

    def __init__(self, provider: MetricsProvider) -> None:
        self._provider = provider

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        assert isinstance(params, QueryMetricsInput)
        series = await self._provider.query(
            MetricQuery(
                metric_name=params.metric_name,
                service=params.service,
                start=params.start,
                end=params.end,
                step_seconds=params.step_seconds,
            )
        )
        if not series.points:
            return [
                _evidence(
                    context,
                    source_type=EvidenceSourceType.METRIC,
                    source_name="demo-metrics",
                    service=params.service,
                    timestamp=params.end,
                    summary=f"No data for {params.metric_name} on {params.service} in this window",
                    raw_reference=f'{params.metric_name}{{service="{params.service}"}}',
                    attributes={"metric_name": params.metric_name},
                )
            ]

        first, last = series.points[0], series.points[-1]
        peak = max(series.points, key=lambda p: p.value)
        summary = (
            f"{params.metric_name} on {params.service}: {first.value}{series.unit} -> "
            f"{last.value}{series.unit} (peak {peak.value}{series.unit})"
        )
        return [
            _evidence(
                context,
                source_type=EvidenceSourceType.METRIC,
                source_name="demo-metrics",
                service=params.service,
                timestamp=last.timestamp,
                summary=summary,
                raw_reference=f'{params.metric_name}{{service="{params.service}"}}',
                attributes={
                    "metric_name": params.metric_name,
                    "unit": series.unit,
                    "first_value": first.value,
                    "last_value": last.value,
                    "peak_value": peak.value,
                    "points": [p.model_dump(mode="json") for p in series.points],
                },
            )
        ]


class InspectTraceInput(BaseModel):
    service: str
    start: datetime
    end: datetime
    min_duration_ms: float | None = None
    limit: int = Field(default=10, ge=1, le=100)


class InspectTraceTool(Tool):
    name = "inspect_trace"
    description = "Search distributed traces for a service within a time window."
    input_model = InspectTraceInput

    def __init__(self, provider: TraceProvider) -> None:
        self._provider = provider

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        assert isinstance(params, InspectTraceInput)
        traces = await self._provider.search(
            TraceQuery(
                service=params.service,
                start=params.start,
                end=params.end,
                min_duration_ms=params.min_duration_ms,
                limit=params.limit,
            )
        )
        evidence = []
        for trace in traces:
            slow_span = max(trace.spans, key=lambda s: s.duration_ms)
            summary = (
                f"Trace {trace.trace_id} on {trace.root_service}: {trace.duration_ms}ms total, "
                f"slowest span '{slow_span.operation}' on {slow_span.service} "
                f"({slow_span.duration_ms}ms, {slow_span.status})"
            )
            evidence.append(
                _evidence(
                    context,
                    source_type=EvidenceSourceType.TRACE,
                    source_name="demo-traces",
                    service=trace.root_service,
                    timestamp=trace.start,
                    summary=summary,
                    raw_reference=trace.trace_id,
                    attributes={
                        "duration_ms": trace.duration_ms,
                        "spans": [s.model_dump(mode="json") for s in trace.spans],
                    },
                )
            )
        return evidence


class GetDeploymentsInput(BaseModel):
    service: str | None = None
    start: datetime
    end: datetime


class GetDeploymentsTool(Tool):
    name = "get_deployments"
    description = "List deployment events within a time window, optionally filtered by service."
    input_model = GetDeploymentsInput

    def __init__(self, provider: DeploymentProvider) -> None:
        self._provider = provider

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        assert isinstance(params, GetDeploymentsInput)
        deployments = await self._provider.list_deployments(
            DeploymentQuery(service=params.service, start=params.start, end=params.end)
        )
        return [
            _evidence(
                context,
                source_type=EvidenceSourceType.DEPLOYMENT,
                source_name="demo-deployments",
                service=d.service,
                timestamp=d.deployed_at,
                summary=f"{d.service} deployed {d.version} by {d.deployed_by}: {d.change_summary}",
                raw_reference=f"{d.service}@{d.version}",
                attributes={
                    "version": d.version,
                    "deployed_by": d.deployed_by,
                    "change_summary": d.change_summary,
                },
            )
            for d in deployments
        ]


class GetServiceTopologyInput(BaseModel):
    pass


class GetServiceTopologyTool(Tool):
    name = "get_service_topology"
    description = "Return the service dependency graph."
    input_model = GetServiceTopologyInput

    def __init__(self, provider: DeploymentProvider) -> None:
        self._provider = provider

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        topology = await self._provider.get_service_topology()
        edges_str = ", ".join(f"{e.upstream}->{e.downstream}" for e in topology.edges)
        return [
            _evidence(
                context,
                source_type=EvidenceSourceType.DEPLOYMENT,
                source_name="demo-topology",
                service=None,
                timestamp=datetime.now(UTC),
                summary=f"Service topology: {edges_str}",
                raw_reference="service-topology",
                attributes={
                    "services": topology.services,
                    "edges": [e.model_dump(mode="json") for e in topology.edges],
                },
            )
        ]


class RetrieveRunbookInput(BaseModel):
    service: str | None = None
    text_filter: str | None = None


class RetrieveRunbookTool(Tool):
    name = "retrieve_runbook"
    description = "Search operational runbooks, optionally filtered by service or keyword."
    input_model = RetrieveRunbookInput

    def __init__(self, provider: RunbookProvider) -> None:
        self._provider = provider

    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        assert isinstance(params, RetrieveRunbookInput)
        runbooks = await self._provider.search(
            RunbookQuery(service=params.service, text_filter=params.text_filter)
        )
        return [
            _evidence(
                context,
                source_type=EvidenceSourceType.RUNBOOK,
                source_name="demo-runbooks",
                service=rb.service,
                timestamp=datetime.now(UTC),
                summary=f"Runbook: {rb.title}",
                raw_reference=rb.id,
                attributes={"content": rb.content},
            )
            for rb in runbooks
        ]
