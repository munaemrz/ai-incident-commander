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


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Yields a request-scoped session from the app's single `Database`
    instance (created in the lifespan handler, see aic.api.app)."""
    database = request.app.state.database
    async with database.session_factory() as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_settings)]
DbSessionDep = Annotated[AsyncSession, Depends(get_db)]
