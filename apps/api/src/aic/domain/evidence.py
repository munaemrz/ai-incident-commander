"""Evidence: the first-class domain object every hypothesis must cite.

See ADR-004 (why evidence is modeled as a first-class object rather than a
free-form string blob agents drop into a hypothesis). The short version:
if evidence isn't a typed, addressable record with an id, "hypotheses must
cite evidence" is unenforceable — there is nothing to cite.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from aic.core.enums import EvidenceSourceType


class Evidence(BaseModel):
    """One concrete, timestamped fact collected by a tool call.

    `raw_reference` points back at the source system (a log query, a
    PromQL expression, a trace id) so a human can go verify it independently
    of the agent's summary — the summary is not the source of truth.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    source_type: EvidenceSourceType
    source_name: str = Field(description="e.g. 'loki', 'prometheus', 'tempo', 'deploy-api'")
    service: str | None = Field(default=None, description="Service this concerns, if scoped")
    timestamp: datetime = Field(description="When the event occurred (not when collected)")
    collected_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    summary: str = Field(min_length=1, max_length=1000, description="Concise, human-readable fact")
    raw_reference: str = Field(description="Query/id a human can use to inspect the raw source")
    attributes: dict[str, Any] = Field(
        default_factory=dict, description="Structured key/value data"
    )
    collected_by: str = Field(description="Agent name that collected this, e.g. 'logs'")
    tool_call_id: UUID = Field(
        description="Ties this to the exact tool invocation that produced it"
    )
