"""Incident + investigation endpoints — section 12 of the project brief.

Investigations run as an in-process background task
(`aic.orchestration.InvestigationRunner`), not synchronously in the
request: `POST .../investigate` returns as soon as the run is scheduled,
not when it finishes. Live progress is `GET .../events` (SSE); final
results are the evidence/hypotheses/actions endpoints, populated once the
investigation completes.

**Known limitation**: every investigation currently runs against the
Phase 2 demo tool registry — there's no real telemetry backend yet
(Phase 6). An incident about a service the demo dataset doesn't know about
correctly returns "insufficient evidence," not because nothing is wrong,
but because there's nowhere real to look yet.
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from aic.api.dependencies import (
    EventBusDep,
    IncidentRepositoryDep,
    InvestigationRepositoryDep,
    InvestigationRunnerDep,
)
from aic.core.enums import IncidentSeverity, IncidentStatus, InvestigationStatus
from aic.core.exceptions import IncidentNotFoundError
from aic.domain.evidence import Evidence
from aic.domain.hypothesis import RootCauseHypothesis
from aic.domain.incident import Incident
from aic.domain.remediation import RemediationAction

router = APIRouter(prefix="/api/v1", tags=["incidents"])


class IncidentCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    severity: IncidentSeverity
    affected_services: list[str] = Field(default_factory=list)
    # No `created_by` yet — Phase 5 adds authenticated users; every
    # incident is attributed to "anonymous" until then rather than
    # trusting a client-supplied identity.


class InvestigateResponse(BaseModel):
    investigation_id: UUID
    status: InvestigationStatus


@router.post("/incidents", status_code=status.HTTP_201_CREATED)
async def create_incident(body: IncidentCreateRequest, repo: IncidentRepositoryDep) -> Incident:
    incident = Incident(
        title=body.title,
        description=body.description,
        severity=body.severity,
        affected_services=body.affected_services,
        created_by="anonymous",
    )
    return await repo.create(incident)


@router.get("/incidents")
async def list_incidents(
    repo: IncidentRepositoryDep,
    status_filter: Annotated[IncidentStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Incident]:
    return await repo.list(status=status_filter, limit=limit, offset=offset)


@router.get("/incidents/{incident_id}")
async def get_incident(incident_id: UUID, repo: IncidentRepositoryDep) -> Incident:
    incident = await repo.get(incident_id)
    if incident is None:
        raise IncidentNotFoundError(str(incident_id))
    return incident


@router.post("/incidents/{incident_id}/investigate", status_code=status.HTTP_202_ACCEPTED)
async def start_investigation(
    incident_id: UUID,
    background_tasks: BackgroundTasks,
    repo: IncidentRepositoryDep,
    runner: InvestigationRunnerDep,
) -> InvestigateResponse:
    incident = await repo.get(incident_id)
    if incident is None:
        raise IncidentNotFoundError(str(incident_id))

    await repo.update_status(
        incident_id, expected_version=incident.version, status=IncidentStatus.INVESTIGATING
    )
    investigation_id = uuid4()
    background_tasks.add_task(runner.run, incident_id, investigation_id)
    return InvestigateResponse(
        investigation_id=investigation_id, status=InvestigationStatus.PENDING
    )


@router.get("/incidents/{incident_id}/evidence")
async def get_incident_evidence(
    incident_id: UUID, repo: InvestigationRepositoryDep
) -> list[Evidence]:
    return await repo.get_evidence(incident_id)


@router.get("/incidents/{incident_id}/hypotheses")
async def get_incident_hypotheses(
    incident_id: UUID, repo: InvestigationRepositoryDep
) -> list[RootCauseHypothesis]:
    return await repo.get_hypotheses(incident_id)


@router.get("/incidents/{incident_id}/actions")
async def get_incident_actions(
    incident_id: UUID, repo: InvestigationRepositoryDep
) -> list[RemediationAction]:
    return await repo.get_actions(incident_id)


@router.get("/incidents/{incident_id}/events")
async def stream_incident_events(incident_id: UUID, event_bus: EventBusDep) -> StreamingResponse:
    """Server-Sent Events. Only delivers events published *after* the
    client connects — a client connecting after an investigation has
    already finished sees nothing further; use the evidence/hypotheses/
    actions endpoints for final results instead. No chain-of-thought is
    ever in this stream — see `aic.events.models`."""

    async def event_source() -> AsyncGenerator[str, None]:
        async for event in event_bus.subscribe(str(incident_id)):
            payload = json.dumps(event.model_dump(mode="json"))
            yield f"event: {event.event_type}\ndata: {payload}\n\n"

    return StreamingResponse(event_source(), media_type="text/event-stream")
