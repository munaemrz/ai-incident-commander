"""Maps `aic.core.exceptions` domain errors to HTTP responses.

Registered once via `install_exception_handlers(app)` in `aic.api.app`.
Routers raise domain exceptions and never construct HTTPException themselves
for these cases — see ADR on error handling in docs/architecture/.
"""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from aic.api.schemas import ErrorResponse
from aic.core.exceptions import (
    ActionNotApprovableError,
    AuthenticationError,
    AuthorizationError,
    ConcurrencyConflictError,
    InvalidStateTransitionError,
    NotFoundError,
    ToolPermissionError,
    ToolValidationError,
)


def _error(code: str, message: str, status_code: int, **details: object) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=ErrorResponse(error_code=code, message=message, details=details).model_dump(),
    )


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return _error("not_found", str(exc), status.HTTP_404_NOT_FOUND)

    @app.exception_handler(AuthenticationError)
    async def _unauthenticated(_: Request, exc: AuthenticationError) -> JSONResponse:
        return _error("unauthenticated", str(exc), status.HTTP_401_UNAUTHORIZED)

    @app.exception_handler(AuthorizationError)
    async def _unauthorized(_: Request, exc: AuthorizationError) -> JSONResponse:
        return _error(
            "forbidden",
            str(exc),
            status.HTTP_403_FORBIDDEN,
            required_permission=exc.required_permission,
        )

    @app.exception_handler(ConcurrencyConflictError)
    async def _conflict(_: Request, exc: ConcurrencyConflictError) -> JSONResponse:
        return _error("conflict", str(exc), status.HTTP_409_CONFLICT)

    @app.exception_handler(ActionNotApprovableError)
    async def _not_approvable(_: Request, exc: ActionNotApprovableError) -> JSONResponse:
        return _error("invalid_state_transition", str(exc), status.HTTP_409_CONFLICT)

    @app.exception_handler(InvalidStateTransitionError)
    async def _invalid_transition(_: Request, exc: InvalidStateTransitionError) -> JSONResponse:
        return _error("invalid_state_transition", str(exc), status.HTTP_409_CONFLICT)

    @app.exception_handler(ToolValidationError)
    async def _tool_validation(_: Request, exc: ToolValidationError) -> JSONResponse:
        return _error("invalid_request", str(exc), status.HTTP_422_UNPROCESSABLE_ENTITY)

    @app.exception_handler(ToolPermissionError)
    async def _tool_permission(_: Request, exc: ToolPermissionError) -> JSONResponse:
        return _error("forbidden", str(exc), status.HTTP_403_FORBIDDEN)
