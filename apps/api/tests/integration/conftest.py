"""Integration-suite fixtures: real Postgres, reachable via DATABASE_URL
(defaults to the docker-compose service on the host-mapped port). Tests here
skip cleanly — not fail — if Postgres isn't reachable, so `tests/unit` stays
runnable with zero setup while this suite still runs for real in CI and for
anyone with `make docker-up` running locally.

Runs against a *separate* database from the one `make migrate`/the app
targets — `{name}_test` alongside whatever database `DATABASE_URL` points
at, auto-created on first use. Early on, this suite ran directly against
the app's own dev database; `Base.metadata.drop_all()` after each test
doesn't distinguish "created by this fixture" from "created by Alembic," so
it silently wiped the real migrated schema down to nothing. Isolating the
two is what actually fixes that, not just remembering to re-migrate after.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from urllib.parse import urlsplit, urlunsplit

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from aic.db.base import Base
from aic.db.session import Database

_APP_DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+asyncpg://aic:aic@localhost:5434/aic"
)


def _test_database_url(app_url: str) -> str:
    parts = urlsplit(app_url)
    db_name = parts.path.lstrip("/")
    return urlunsplit(parts._replace(path=f"/{db_name}_test"))


INTEGRATION_DATABASE_URL = _test_database_url(_APP_DATABASE_URL)


async def _postgres_reachable() -> bool:
    db = Database(_APP_DATABASE_URL)
    try:
        async with db.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 — reachability probe, any failure means "skip"
        return False
    finally:
        await db.dispose()


async def _ensure_test_database_exists() -> None:
    """Connects to the app's own database (guaranteed to exist) just to
    issue `CREATE DATABASE` for the test one — Postgres has no
    `CREATE DATABASE IF NOT EXISTS`, and you can't create a database while
    connected to itself."""
    parts = urlsplit(INTEGRATION_DATABASE_URL)
    test_db_name = parts.path.lstrip("/")

    admin_engine = create_async_engine(_APP_DATABASE_URL, isolation_level="AUTOCOMMIT")
    try:
        async with admin_engine.connect() as conn:
            exists = await conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": test_db_name}
            )
            if not exists:
                await conn.execute(text(f'CREATE DATABASE "{test_db_name}"'))
    finally:
        await admin_engine.dispose()


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    if not await _postgres_reachable():
        pytest.skip(f"Postgres not reachable at {_APP_DATABASE_URL}; run `make docker-up`")

    await _ensure_test_database_exists()

    database = Database(INTEGRATION_DATABASE_URL)
    async with database.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with database.session_factory() as session:
        yield session

    async with database.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await database.dispose()
