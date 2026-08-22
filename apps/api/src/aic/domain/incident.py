"""Incident: the top-level case an investigation is opened against."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from aic.core.enums import IncidentSeverity, IncidentStatus


class TimeWindow(BaseModel):
    """The time range an investigation should focus telemetry queries on.
    Set by the Triage agent, refined if evidence points outside it."""

    start: datetime
    end: datetime

    def widened(self, minutes: int) -> TimeWindow:
        from datetime import timedelta

        return TimeWindow(
            start=self.start - timedelta(minutes=minutes),
            end=self.end + timedelta(minutes=minutes),
        )


class Incident(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)

    severity: IncidentSeverity
    status: IncidentStatus = IncidentStatus.OPEN

    affected_services: list[str] = Field(default_factory=list)
    time_window: TimeWindow | None = None

    created_by: str = Field(description="user id of the reporter")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    version: int = Field(default=0, description="Optimistic-lock version")
