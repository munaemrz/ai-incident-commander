"""FastAPI dependency providers.

Everything routers need is injected through here — nothing is imported as a
bare module-level global — so tests can override individual dependencies
(`app.dependency_overrides[...]`) without monkeypatching.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from aic.core.config import Settings, get_settings
from aic.db.repositories.incident_repository import IncidentRepository
from aic.db.repositories.investigation_repository import InvestigationRepository
from aic.events.bus import EventBus
from aic.orchestration.investigation_runner import InvestigationRunner


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Yields a request-scoped session from the app's single `Database`
    instance (created in the lifespan handler, see aic.api.app)."""
    database = request.app.state.database
    async with database.session_factory() as session:
        yield session


def get_event_bus(request: Request) -> EventBus:
    return request.app.state.event_bus  # type: ignore[no-any-return]


def get_investigation_runner(request: Request) -> InvestigationRunner:
    return request.app.state.investigation_runner  # type: ignore[no-any-return]


def get_incident_repository(db: Annotated[AsyncSession, Depends(get_db)]) -> IncidentRepository:
    return IncidentRepository(db)


def get_investigation_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvestigationRepository:
    return InvestigationRepository(db)


SettingsDep = Annotated[Settings, Depends(get_settings)]
DbSessionDep = Annotated[AsyncSession, Depends(get_db)]
EventBusDep = Annotated[EventBus, Depends(get_event_bus)]
InvestigationRunnerDep = Annotated[InvestigationRunner, Depends(get_investigation_runner)]
IncidentRepositoryDep = Annotated[IncidentRepository, Depends(get_incident_repository)]
InvestigationRepositoryDep = Annotated[
    InvestigationRepository, Depends(get_investigation_repository)
]
