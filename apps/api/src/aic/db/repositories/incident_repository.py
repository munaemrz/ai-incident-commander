"""Translates between `aic.domain.incident.Incident` and `IncidentRecord`
— see the module docstring on `aic.db.models` for why this translation
lives here and nowhere else."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aic.core.enums import IncidentStatus
from aic.core.exceptions import ConcurrencyConflictError, IncidentNotFoundError
from aic.db.models import IncidentRecord
from aic.domain.incident import Incident, TimeWindow


def _to_domain(record: IncidentRecord) -> Incident:
    time_window = None
    if record.time_window_start and record.time_window_end:
        time_window = TimeWindow(start=record.time_window_start, end=record.time_window_end)
    return Incident(
        id=record.id,
        title=record.title,
        description=record.description,
        severity=record.severity,
        status=record.status,
        affected_services=list(record.affected_services),
        time_window=time_window,
        created_by=record.created_by,
        created_at=record.created_at,
        updated_at=record.updated_at,
        version=record.version,
    )


class IncidentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, incident: Incident) -> Incident:
        record = IncidentRecord(
            id=incident.id,
            title=incident.title,
            description=incident.description,
            severity=incident.severity,
            status=incident.status,
            affected_services=incident.affected_services,
            time_window_start=incident.time_window.start if incident.time_window else None,
            time_window_end=incident.time_window.end if incident.time_window else None,
            created_by=incident.created_by,
            created_at=incident.created_at,
            updated_at=incident.updated_at,
            version=incident.version,
        )
        self._session.add(record)
        await self._session.commit()
        return incident

    async def get(self, incident_id: UUID) -> Incident | None:
        record = await self._session.get(IncidentRecord, incident_id)
        return _to_domain(record) if record else None

    async def list(
        self, *, status: IncidentStatus | None = None, limit: int = 50, offset: int = 0
    ) -> list[Incident]:
        stmt = (
            select(IncidentRecord)
            .order_by(IncidentRecord.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        if status is not None:
            stmt = stmt.where(IncidentRecord.status == status)
        result = await self._session.execute(stmt)
        return [_to_domain(r) for r in result.scalars().all()]

    async def update_status(
        self, incident_id: UUID, *, expected_version: int, status: IncidentStatus
    ) -> Incident:
        record = await self._session.get(IncidentRecord, incident_id)
        if record is None:
            raise IncidentNotFoundError(str(incident_id))
        if record.version != expected_version:
            raise ConcurrencyConflictError("Incident", str(incident_id))
        record.status = status
        record.updated_at = datetime.now(UTC)
        record.version = expected_version + 1
        await self._session.commit()
        return _to_domain(record)
