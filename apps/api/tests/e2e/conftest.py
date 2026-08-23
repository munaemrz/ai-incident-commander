"""End-to-end fixtures: the real app (`create_app`), driven purely over
HTTP via `TestClient`, against real Postgres (the same isolated
`{db}_test` database `tests/integration` uses — see that package's
conftest for why it's isolated from the app's own dev database). Skips
cleanly if Postgres isn't reachable, same convention as `tests/integration`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

from aic.api.app import create_app
from aic.core.config import Settings
from aic.db.base import Base
from aic.db.session import Database
from tests.integration.conftest import (
    INTEGRATION_DATABASE_URL,
    _ensure_test_database_exists,
    _postgres_reachable,
)


@pytest_asyncio.fixture
async def _e2e_schema() -> AsyncIterator[None]:
    if not await _postgres_reachable():
        pytest.skip("Postgres not reachable; run `make docker-up`")
    await _ensure_test_database_exists()

    db = Database(INTEGRATION_DATABASE_URL)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await db.dispose()

    yield

    db = Database(INTEGRATION_DATABASE_URL)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await db.dispose()


@pytest.fixture
def client(_e2e_schema: None) -> Iterator[TestClient]:
    settings = Settings(
        environment="test",
        database_url=INTEGRATION_DATABASE_URL,
        jwt_secret_key="test-secret",
        otel_traces_enabled=False,
        llm_provider="mock",
        max_investigation_iterations=2,
    )
    app = create_app(settings)
    with TestClient(app) as c:
        yield c
