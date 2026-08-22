"""Demo (mock) provider implementations — the only concrete providers that
exist today. Each serves data from `aic.tools.demo.scenario`, deterministic
relative to `anchor` (defaults to "now" so the demo always looks live; tests
pin it). Swapping these for real Prometheus/Loki/Tempo/deploy-API-backed
providers later means writing new classes against the same interfaces in
`aic.tools.providers.base` — nothing else changes. See ADR-0006.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from aic.tools.demo import scenario as sc
from aic.tools.providers.base import (
    DeploymentEvent,
    DeploymentProvider,
    DeploymentQuery,
    LogEntry,
    LogProvider,
    LogQuery,
    MetricPoint,
    MetricQuery,
    MetricSeries,
    MetricsProvider,
    Runbook,
    RunbookProvider,
    RunbookQuery,
    ServiceTopology,
    ServiceTopologyEdge,
    SpanInfo,
    TraceProvider,
    TraceQuery,
    TraceSummary,
)


def _now(anchor: datetime | None) -> datetime:
    return anchor or datetime.now(UTC)


class DemoLogProvider(LogProvider):
    def __init__(self, anchor: datetime | None = None) -> None:
        self._anchor = anchor

    async def search(self, query: LogQuery) -> list[LogEntry]:
        demo = sc.DemoScenario(anchor=_now(self._anchor))
        results = []
        for template in sc.log_entries(demo):
            timestamp = demo.anchor - timedelta(minutes=template.minutes_before_anchor)
            if template.service != query.service:
                continue
            if not (query.start <= timestamp <= query.end):
                continue
            if query.text_filter and query.text_filter.lower() not in template.message.lower():
                continue
            results.append(
                LogEntry(
                    timestamp=timestamp,
                    service=template.service,
                    level=template.level,
                    message=template.message,
                    attributes=template.attributes,
                )
            )
        results.sort(key=lambda e: e.timestamp)
        return results[: query.limit]


class DemoMetricsProvider(MetricsProvider):
    def __init__(self, anchor: datetime | None = None) -> None:
        self._anchor = anchor

    async def query(self, query: MetricQuery) -> MetricSeries:
        demo = sc.DemoScenario(anchor=_now(self._anchor))
        profiles = sc.METRIC_PROFILES.get(query.metric_name, {})
        profile = profiles.get(query.service)
        if profile is None:
            # Unknown metric/service combination: a flat, uneventful
            # series — honest "nothing happening here," not an error.
            return MetricSeries(
                metric_name=query.metric_name, service=query.service, unit="", points=[]
            )

        points = []
        t = query.start
        step = timedelta(seconds=query.step_seconds)
        while t <= query.end:
            points.append(MetricPoint(timestamp=t, value=round(profile.value_at(demo, t), 2)))
            t += step
        return MetricSeries(
            metric_name=query.metric_name, service=query.service, unit=profile.unit, points=points
        )


class DemoTraceProvider(TraceProvider):
    def __init__(self, anchor: datetime | None = None) -> None:
        self._anchor = anchor

    async def search(self, query: TraceQuery) -> list[TraceSummary]:
        demo = sc.DemoScenario(anchor=_now(self._anchor))
        traces: list[TraceSummary] = []

        # One representative trace every ~90s across the requested window,
        # capped at query.limit — enough to show the before/after contrast
        # without an unbounded list.
        t = query.start
        step = timedelta(seconds=90)
        while t <= query.end and len(traces) < query.limit:
            if query.service == sc.CHECKOUT_SERVICE:
                traces.append(self._checkout_trace(demo, t))
            elif query.service == sc.API_GATEWAY:
                traces.append(self._gateway_trace(demo, t))
            t += step

        if query.min_duration_ms is not None:
            traces = [tr for tr in traces if tr.duration_ms >= query.min_duration_ms]
        return traces

    @staticmethod
    def _checkout_trace(demo: sc.DemoScenario, t: datetime) -> TraceSummary:
        phase = demo.phase(t)
        db_span_ms = 10 + phase * (1150 - 10)
        total_ms = 20 + db_span_ms
        trace_id = f"trace-{int(t.timestamp())}"
        return TraceSummary(
            trace_id=trace_id,
            root_service=sc.CHECKOUT_SERVICE,
            start=t,
            duration_ms=round(total_ms, 1),
            spans=[
                SpanInfo(
                    span_id=f"{trace_id}-checkout",
                    parent_span_id=None,
                    service=sc.CHECKOUT_SERVICE,
                    operation="POST /checkout",
                    start=t,
                    duration_ms=round(total_ms, 1),
                    status="error" if phase > 0.5 else "ok",
                ),
                SpanInfo(
                    span_id=f"{trace_id}-db",
                    parent_span_id=f"{trace_id}-checkout",
                    service=sc.POSTGRES,
                    operation="db.query checkout_order_insert",
                    start=t,
                    duration_ms=round(db_span_ms, 1),
                    status="error" if phase > 0.5 else "ok",
                    attributes={"pool_wait_ms": round(phase * 500, 1)},
                ),
            ],
        )

    @staticmethod
    def _gateway_trace(demo: sc.DemoScenario, t: datetime) -> TraceSummary:
        phase = demo.phase(t)
        checkout_ms = 20 + phase * (1160 - 20)
        total_ms = 25 + checkout_ms
        trace_id = f"trace-{int(t.timestamp())}-gw"
        return TraceSummary(
            trace_id=trace_id,
            root_service=sc.API_GATEWAY,
            start=t,
            duration_ms=round(total_ms, 1),
            spans=[
                SpanInfo(
                    span_id=f"{trace_id}-gw",
                    parent_span_id=None,
                    service=sc.API_GATEWAY,
                    operation="POST /api/checkout",
                    start=t,
                    duration_ms=round(total_ms, 1),
                    status="error" if phase > 0.5 else "ok",
                ),
                SpanInfo(
                    span_id=f"{trace_id}-call",
                    parent_span_id=f"{trace_id}-gw",
                    service=sc.CHECKOUT_SERVICE,
                    operation="POST /checkout",
                    start=t,
                    duration_ms=round(checkout_ms, 1),
                    status="error" if phase > 0.5 else "ok",
                ),
            ],
        )


class DemoDeploymentProvider(DeploymentProvider):
    def __init__(self, anchor: datetime | None = None) -> None:
        self._anchor = anchor

    async def list_deployments(self, query: DeploymentQuery) -> list[DeploymentEvent]:
        demo = sc.DemoScenario(anchor=_now(self._anchor))
        events = []
        for event in sc.deployment_events(demo):
            if query.service and event.service != query.service:
                continue
            if not (query.start <= event.deployed_at <= query.end):
                continue
            events.append(event)
        return events

    async def get_service_topology(self) -> ServiceTopology:
        return ServiceTopology(
            services=list(sc.ALL_SERVICES),
            edges=[ServiceTopologyEdge(upstream=u, downstream=d) for u, d in sc.topology_edges()],
        )


class DemoRunbookProvider(RunbookProvider):
    async def search(self, query: RunbookQuery) -> list[Runbook]:
        runbook = Runbook(
            id="rb-checkout-latency",
            title="Checkout Service: Elevated Latency / Errors",
            service=sc.CHECKOUT_SERVICE,
            content=sc.RUNBOOK_CONTENT,
            url=None,
        )
        if query.service and query.service != runbook.service:
            return []
        if query.text_filter and query.text_filter.lower() not in runbook.content.lower():
            return []
        return [runbook]
