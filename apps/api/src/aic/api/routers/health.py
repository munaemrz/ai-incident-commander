"""Liveness/readiness endpoints.

`/health` is a liveness check: the process is up, nothing more. `/ready`
actually touches the database, so an orchestrator (Docker healthcheck,
k8s readiness probe) can tell "process started" apart from "can actually
serve traffic".
"""

from __future__ import annotations

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from aic.api.dependencies import DbSessionDep

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(db: DbSessionDep) -> JSONResponse:
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 — readiness must never raise, only report
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "reason": str(exc)},
        )
    return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ready"})
