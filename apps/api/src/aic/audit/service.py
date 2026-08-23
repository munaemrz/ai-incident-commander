"""The audit sink: where `AuditEvent`s actually go.

An interface (`AuditSink`) rather than a bare "write to the audit_events
table" call, so the tool layer (Phase 2) and later the agent graph (Phase 3)
can emit audit events without depending on SQLAlchemy or a live DB session —
tests use `InMemoryAuditSink`; the real API wires `DbAuditSink`.
"""

from __future__ import annotations

from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aic.db.models import AuditEventRecord
from aic.domain.audit import AuditEvent


class AuditSink(Protocol):
    async def record(self, event: AuditEvent) -> None: ...


class InMemoryAuditSink:
    """Collects events in a list — used by tests that want to assert on
    what was audited without a database."""

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> None:
        self.events.append(event)


class DbAuditSink:
    """Persists directly to `audit_events` — one short-lived session per
    `record()` call, opened from a session *factory*, not one session held
    across calls.

    That distinction matters here specifically: `ToolRegistry.execute`
    calls `record()` from every tool call, and investigator agents
    (Logs/Metrics/Trace/Deployment) run as genuinely concurrent LangGraph
    branches (ADR-0002) — several calling `record()` at the same moment.
    `AsyncSession` is not safe for concurrent use from multiple tasks; a
    single shared session here produced a real, reproducible
    `InvalidRequestError` ("session is provisioning a new connection;
    concurrent operations are not permitted") the first time this ran
    against real Postgres with genuine concurrency, rather than the
    sequential test paths that exercised it before. A fresh session per
    write is the standard fix — audit writes are small and independent, so
    the extra connection churn is a non-issue.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def record(self, event: AuditEvent) -> None:
        async with self._session_factory() as session:
            session.add(
                AuditEventRecord(
                    id=event.id,
                    timestamp=event.timestamp,
                    incident_id=event.incident_id,
                    actor_type=event.actor_type,
                    actor_id=event.actor_id,
                    event_type=event.event_type,
                    resource_type=event.resource_type,
                    resource_id=event.resource_id,
                    details=event.details,
                )
            )
            await session.commit()
