"""Shared API-layer schemas not specific to one resource."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Uniform error envelope returned for every non-2xx response.

    Every domain exception maps to exactly one of these via
    `aic.api.errors` — routers never build their own ad-hoc error bodies.
    """

    error_code: str = Field(description="Machine-readable code, e.g. 'incident_not_found'")
    message: str = Field(description="Human-readable detail, safe to display")
    details: dict[str, Any] = Field(default_factory=dict)
