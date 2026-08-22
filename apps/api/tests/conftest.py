"""Shared pytest fixtures.

Unit tests run against a throwaway SQLite file (via aiosqlite), never real
Postgres — that's what `tests/integration` is for. Our schema deliberately
avoids Postgres-only column types (see aic.db.models docstring) specifically
so this works.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from aic.api.app import create_app
from aic.core.config import Settings
from aic.db.base import Base


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test.db"
    # Create the schema synchronously up front — simpler than reaching into
    # the app's async engine from a sync fixture, and SQLite happily accepts
    # a second (async) engine opening the same file afterwards.
    sync_engine = create_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(sync_engine)
    sync_engine.dispose()

    return Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{db_file}",
        redis_url="redis://localhost:6379/15",
        otel_traces_enabled=False,
        jwt_secret_key="test-secret",
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    app = create_app(test_settings)
    with TestClient(app) as c:
        yield c
