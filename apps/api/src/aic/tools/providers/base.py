"""Provider interfaces: the only way a `Tool` (aic.tools.catalog) touches a
telemetry backend. Swapping the demo implementations (aic.tools.demo) for
real ones (Prometheus/Loki/Tempo/a deploy API) later means writing a new
class against these same interfaces — no change to any `Tool` or agent.
See ADR-0006.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# --- Logs ---


class LogQuery(BaseModel):
    service: str
    start: datetime
    end: datetime
    text_filter: str | None = Field(default=None, description="Substring/keyword filter")
    limit: int = Field(default=100, ge=1, le=1000)


class LogEntry(BaseModel):
    timestamp: datetime
    service: str
    level: Literal["debug", "info", "warning", "error"]
    message: str
    attributes: dict[str, Any] = Field(default_factory=dict)


class LogProvider(ABC):
    @abstractmethod
    async def search(self, query: LogQuery) -> list[LogEntry]:
        """Raise `aic.core.exceptions.ProviderUnavailableError` if the
        backend can't be reached — never return a fabricated result."""
        raise NotImplementedError


# --- Metrics ---


class MetricQuery(BaseModel):
    metric_name: str = Field(description="e.g. 'http_request_duration_p99_ms'")
    service: str
    start: datetime
    end: datetime
    step_seconds: int = Field(default=60, ge=1)


class MetricPoint(BaseModel):
    timestamp: datetime
    value: float


class MetricSeries(BaseModel):
    metric_name: str
    service: str
    unit: str
    points: list[MetricPoint]


class MetricsProvider(ABC):
    @abstractmethod
    async def query(self, query: MetricQuery) -> MetricSeries:
        raise NotImplementedError


# --- Traces ---


class TraceQuery(BaseModel):
    service: str
    start: datetime
    end: datetime
    min_duration_ms: float | None = None
    limit: int = Field(default=20, ge=1, le=200)


class SpanInfo(BaseModel):
    span_id: str
    parent_span_id: str | None
    service: str
    operation: str
    start: datetime
    duration_ms: float
    status: Literal["ok", "error"]
    attributes: dict[str, Any] = Field(default_factory=dict)


class TraceSummary(BaseModel):
    trace_id: str
    root_service: str
    start: datetime
    duration_ms: float
    spans: list[SpanInfo]


class TraceProvider(ABC):
    @abstractmethod
    async def search(self, query: TraceQuery) -> list[TraceSummary]:
        raise NotImplementedError


# --- Deployments + topology ---


class DeploymentQuery(BaseModel):
    service: str | None = None
    start: datetime
    end: datetime


class DeploymentEvent(BaseModel):
    service: str
    version: str
    deployed_at: datetime
    deployed_by: str
    change_summary: str


class ServiceTopologyEdge(BaseModel):
    upstream: str
    downstream: str


class ServiceTopology(BaseModel):
    services: list[str]
    edges: list[ServiceTopologyEdge]


class DeploymentProvider(ABC):
    @abstractmethod
    async def list_deployments(self, query: DeploymentQuery) -> list[DeploymentEvent]:
        raise NotImplementedError

    @abstractmethod
    async def get_service_topology(self) -> ServiceTopology:
        raise NotImplementedError


# --- Runbooks ---


class RunbookQuery(BaseModel):
    service: str | None = None
    text_filter: str | None = None


class Runbook(BaseModel):
    id: str
    title: str
    service: str | None
    content: str
    url: str | None = None


class RunbookProvider(ABC):
    @abstractmethod
    async def search(self, query: RunbookQuery) -> list[Runbook]:
        raise NotImplementedError
