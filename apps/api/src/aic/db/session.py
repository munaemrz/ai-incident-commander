"""Async SQLAlchemy engine/session factory.

One engine per process, built lazily from `Settings.database_url` so tests
can point it at SQLite (or a separate Postgres test DB) without touching this
module.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def make_engine(database_url: str, *, echo: bool = False) -> AsyncEngine:
    return create_async_engine(database_url, echo=echo, pool_pre_ping=True)


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


class Database:
    """Thin holder so the FastAPI app can own exactly one engine + session
    factory for its lifetime, wired via `app.state` in `aic.api.app`."""

    def __init__(self, database_url: str, *, echo: bool = False) -> None:
        self.engine = make_engine(database_url, echo=echo)
        self.session_factory = make_session_factory(self.engine)

    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        async with self.session_factory() as session:
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()
