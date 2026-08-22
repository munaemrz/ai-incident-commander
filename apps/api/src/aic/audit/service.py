"""The audit sink: where `AuditEvent`s actually go.

An interface (`AuditSink`) rather than a bare "write to the audit_events
table" call, so the tool layer (Phase 2) and later the agent graph (Phase 3)
can emit audit events without depending on SQLAlchemy or a live DB session —
tests use `InMemoryAuditSink`; the real API wires `DbAuditSink`.
"""

from __future__ import annotations

from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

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
    """Persists directly to `audit_events`. Takes an `AsyncSession` per call
    (not held across calls) since the sink outlives any single request or
    tool call — see `aic.db.session.Database`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(self, event: AuditEvent) -> None:
        self._session.add(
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
        await self._session.commit()
