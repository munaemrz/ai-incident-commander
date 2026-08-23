"""`GET /api/v1/audit-events` — section 17: the audit trail is queryable
via the API, not just something to grep out of application logs."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select

from aic.api.dependencies import DbSessionDep
from aic.db.models import AuditEventRecord
from aic.domain.audit import AuditEvent

router = APIRouter(prefix="/api/v1", tags=["audit"])


@router.get("/audit-events")
async def list_audit_events(
    db: DbSessionDep,
    incident_id: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AuditEvent]:
    stmt = (
        select(AuditEventRecord)
        .order_by(AuditEventRecord.timestamp.desc())
        .limit(limit)
        .offset(offset)
    )
    if incident_id is not None:
        stmt = stmt.where(AuditEventRecord.incident_id == incident_id)
    result = await db.execute(stmt)
    return [
        AuditEvent(
            id=r.id,
            timestamp=r.timestamp,
            incident_id=r.incident_id,
            actor_type=r.actor_type,
            actor_id=r.actor_id,
            event_type=r.event_type,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            details=r.details,
        )
        for r in result.scalars().all()
    ]
