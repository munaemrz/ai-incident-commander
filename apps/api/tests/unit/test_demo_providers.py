"""Tests for the demo dataset (section 8): the root cause must be
*discoverable* from correlated evidence, not asserted anywhere directly.
These tests check the correlation exists — a Root Cause agent (Phase 3)
correlating deployment timing with metric/log/trace changes is a separate,
later concern."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from aic.tools.demo.providers import (
    DemoDeploymentProvider,
    DemoLogProvider,
    DemoMetricsProvider,
    DemoRunbookProvider,
    DemoTraceProvider,
)
from aic.tools.demo.scenario import CHECKOUT_SERVICE, INVENTORY_SERVICE
from aic.tools.providers.base import (
    DeploymentQuery,
    LogQuery,
    MetricQuery,
    RunbookQuery,
    TraceQuery,
)

ANCHOR = datetime(2026, 8, 23, 12, 0, tzinfo=UTC)
WINDOW_START = ANCHOR - timedelta(minutes=15)


class TestDemoMetricsProvider:
    async def test_checkout_latency_rises_after_deployment(self) -> None:
        provider = DemoMetricsProvider(anchor=ANCHOR)
        series = await provider.query(
            MetricQuery(
                metric_name="http_request_duration_p99_ms",
                service=CHECKOUT_SERVICE,
                start=WINDOW_START,
                end=ANCHOR,
                step_seconds=60,
            )
        )
        assert series.points[0].value < 100  # before deployment: baseline ~80ms
        assert series.points[-1].value > 1000  # after: pool exhaustion, ~1400ms

    async def test_unaffected_service_stays_flat(self) -> None:
        provider = DemoMetricsProvider(anchor=ANCHOR)
        series = await provider.query(
            MetricQuery(
                metric_name="http_request_duration_p99_ms",
                service=INVENTORY_SERVICE,
                start=WINDOW_START,
                end=ANCHOR,
                step_seconds=60,
            )
        )
        values = [p.value for p in series.points]
        assert max(values) - min(values) < 15  # only jitter, no incident-driven change

    async def test_unknown_metric_returns_empty_series_not_an_error(self) -> None:
        provider = DemoMetricsProvider(anchor=ANCHOR)
        series = await provider.query(
            MetricQuery(
                metric_name="nonexistent_metric",
                service=CHECKOUT_SERVICE,
                start=WINDOW_START,
                end=ANCHOR,
            )
        )
        assert series.points == []

    async def test_deterministic_across_calls(self) -> None:
        provider = DemoMetricsProvider(anchor=ANCHOR)
        query = MetricQuery(
            metric_name="http_request_duration_p99_ms",
            service=CHECKOUT_SERVICE,
            start=WINDOW_START,
            end=ANCHOR,
        )
        first = await provider.query(query)
        second = await provider.query(query)
        assert first == second


class TestDemoLogProvider:
    async def test_error_logs_appear_only_after_deployment(self) -> None:
        provider = DemoLogProvider(anchor=ANCHOR)
        entries = await provider.search(
            LogQuery(service=CHECKOUT_SERVICE, start=WINDOW_START, end=ANCHOR)
        )
        error_entries = [e for e in entries if e.level == "error"]
        assert error_entries, "expected connection-pool error logs in the window"
        assert all("QueuePool" in e.message for e in error_entries)

    async def test_text_filter_narrows_results(self) -> None:
        provider = DemoLogProvider(anchor=ANCHOR)
        entries = await provider.search(
            LogQuery(
                service=CHECKOUT_SERVICE, start=WINDOW_START, end=ANCHOR, text_filter="QueuePool"
            )
        )
        assert entries
        assert all("QueuePool" in e.message for e in entries)


class TestDemoTraceProvider:
    async def test_db_span_duration_increases_after_deployment(self) -> None:
        provider = DemoTraceProvider(anchor=ANCHOR)
        traces = await provider.search(
            TraceQuery(service=CHECKOUT_SERVICE, start=WINDOW_START, end=ANCHOR, limit=20)
        )
        assert len(traces) >= 2
        earliest, latest = traces[0], traces[-1]
        assert latest.duration_ms > earliest.duration_ms * 5


class TestDemoDeploymentProvider:
    async def test_deployment_time_precedes_the_incident_onset(self) -> None:
        provider = DemoDeploymentProvider(anchor=ANCHOR)
        deployments = await provider.list_deployments(
            DeploymentQuery(service=CHECKOUT_SERVICE, start=WINDOW_START, end=ANCHOR)
        )
        assert len(deployments) == 1
        assert deployments[0].deployed_at < ANCHOR

    async def test_topology_places_checkout_between_gateway_and_db(self) -> None:
        provider = DemoDeploymentProvider(anchor=ANCHOR)
        topology = await provider.get_service_topology()
        pairs = {(e.upstream, e.downstream) for e in topology.edges}
        assert ("api-gateway", CHECKOUT_SERVICE) in pairs
        assert (CHECKOUT_SERVICE, "postgres") in pairs


class TestDemoRunbookProvider:
    async def test_search_by_service_returns_the_checkout_runbook(self) -> None:
        provider = DemoRunbookProvider()
        results = await provider.search(RunbookQuery(service=CHECKOUT_SERVICE))
        assert len(results) == 1
        assert "connection pool" in results[0].content.lower()

    async def test_search_for_unrelated_service_returns_nothing(self) -> None:
        provider = DemoRunbookProvider()
        results = await provider.search(RunbookQuery(service="payment-service"))
        assert results == []
