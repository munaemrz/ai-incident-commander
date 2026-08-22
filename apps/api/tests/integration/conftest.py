"""Integration-suite fixtures: real Postgres, reachable via DATABASE_URL
(defaults to the docker-compose service on the host-mapped port). Tests here
skip cleanly — not fail — if Postgres isn't reachable, so `tests/unit` stays
runnable with zero setup while this suite still runs for real in CI and for
anyone with `make docker-up` running locally.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from aic.db.base import Base
from aic.db.session import Database

INTEGRATION_DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+asyncpg://aic:aic@localhost:5434/aic"
)


async def _postgres_reachable() -> bool:
    db = Database(INTEGRATION_DATABASE_URL)
    try:
        async with db.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 — reachability probe, any failure means "skip"
        return False
    finally:
        await db.dispose()


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    if not await _postgres_reachable():
        pytest.skip(f"Postgres not reachable at {INTEGRATION_DATABASE_URL}; run `make docker-up`")

    database = Database(INTEGRATION_DATABASE_URL)
    async with database.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with database.session_factory() as session:
        yield session

    async with database.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await database.dispose()
