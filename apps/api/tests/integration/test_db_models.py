"""Exercises the SQLAlchemy schema against real Postgres — the naming
convention, JSON columns, enum-as-VARCHAR+CHECK columns, and FK/cascade
behavior all need a real engine to verify; SQLite (used by the unit suite)
tolerates things Postgres wouldn't."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aic.core.enums import ActorType, IncidentSeverity, IncidentStatus
from aic.db.models import AuditEventRecord, IncidentRecord


async def test_incident_round_trips(db_session: AsyncSession) -> None:
    incident = IncidentRecord(
        title="Checkout latency spike",
        description="p99 latency up 15x after a deploy",
        severity=IncidentSeverity.SEV2,
        status=IncidentStatus.OPEN,
        affected_services=["checkout", "payment"],
        created_by="alice@example.com",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db_session.add(incident)
    await db_session.commit()

    fetched = await db_session.get(IncidentRecord, incident.id)
    assert fetched is not None
    assert fetched.title == "Checkout latency spike"
    assert fetched.affected_services == ["checkout", "payment"]
    assert fetched.severity is IncidentSeverity.SEV2


async def test_audit_event_incident_id_is_nullable(db_session: AsyncSession) -> None:
    """System-level audit events (e.g. app startup) aren't tied to an
    incident — `incident_id` must accept NULL, not just be optional in
    the Pydantic layer."""
    event = AuditEventRecord(
        timestamp=datetime.now(UTC),
        incident_id=None,
        actor_type=ActorType.SYSTEM,
        actor_id="system",
        event_type="app.startup",
        resource_type="system",
        resource_id="api",
        details={},
    )
    db_session.add(event)
    await db_session.commit()

    result = await db_session.execute(
        select(AuditEventRecord).where(AuditEventRecord.event_type == "app.startup")
    )
    assert result.scalar_one().incident_id is None
