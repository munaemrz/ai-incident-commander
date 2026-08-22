"""OpenTelemetry SDK setup for the API process itself (see section 20 of the
project brief: observability of the AI system, not just the demo services).

Instrumenting FastAPI/SQLAlchemy is generic APM; the interesting spans this
project adds are around agent execution and tool calls (`aic.telemetry.spans`,
added alongside the agent graph in a later phase) so LLM latency can be
separated from telemetry-query latency in a trace.
"""

from __future__ import annotations

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from aic.core.config import Settings


def configure_tracing(app: FastAPI, settings: Settings) -> None:
    if not settings.otel_traces_enabled:
        return

    resource = Resource.create({SERVICE_NAME: settings.otel_service_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint, insecure=True)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(app)


def get_tracer(name: str) -> trace.Tracer:
    return trace.get_tracer(name)
