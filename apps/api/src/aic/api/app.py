"""FastAPI application factory.

`create_app()` rather than a bare module-level `app = FastAPI()` so tests can
build independently configured instances (different `Settings`, an in-memory
DB) without import-time side effects.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from aic.api.errors import install_exception_handlers
from aic.api.routers import audit, health, incidents
from aic.core.config import Settings, get_settings
from aic.core.logging import configure_logging, get_logger
from aic.db.session import Database
from aic.events.bus import EventBus, InMemoryEventBus, RedisEventBus
from aic.orchestration.investigation_runner import InvestigationRunner
from aic.telemetry.setup import configure_tracing

logger = get_logger(__name__)


def _build_event_bus(settings: Settings) -> EventBus:
    # A single process serving this whole app has no real need for
    # cross-process fan-out, and tests shouldn't need a live Redis just to
    # exercise the SSE endpoint — see the README's architecture note for
    # what Redis is actually for here once more than one API process runs.
    if settings.is_test:
        return InMemoryEventBus()
    return RedisEventBus(settings.redis_url)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        app.state.settings = settings
        app.state.database = Database(settings.database_url)
        app.state.event_bus = _build_event_bus(settings)
        app.state.investigation_runner = InvestigationRunner(
            database=app.state.database, settings=settings, event_bus=app.state.event_bus
        )
        logger.info("app.startup", environment=settings.environment)
        try:
            yield
        finally:
            await app.state.database.dispose()
            logger.info("app.shutdown")

    app = FastAPI(
        title="AI Incident Commander",
        description=(
            "Specialized AI agents investigate production incidents across "
            "logs, metrics, traces and deployments, produce evidence-backed "
            "root-cause hypotheses, and recommend remediation that only "
            "executes after explicit human approval."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    install_exception_handlers(app)
    configure_tracing(app, settings)

    app.include_router(health.router)
    app.include_router(incidents.router)
    app.include_router(audit.router)

    return app


app = create_app()
