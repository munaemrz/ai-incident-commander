"""Root-cause hypotheses. Always evidence-grounded, never presented as fact.

`confidence` is a model-estimated probability, not a guarantee — the API and
UI must always render a hypothesis alongside its evidence and confidence, and
must never collapse it into a bare assertion of "the cause is X".
"""

from __future__ import annotations

from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

from aic.core.enums import HypothesisStatus


class RootCauseHypothesis(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)

    confidence: float = Field(ge=0.0, le=1.0, description="0=no support, 1=fully confirmed")
    implicated_service: str = Field(
        description="The service this hypothesis points at as the cause"
    )

    evidence_ids: list[UUID] = Field(
        default_factory=list, description="Evidence records this hypothesis is grounded in"
    )
    supporting_reasoning: str = Field(
        min_length=1, description="Why the cited evidence supports this hypothesis"
    )
    contradicting_evidence: list[UUID] = Field(
        default_factory=list, description="Evidence that weighs against this hypothesis"
    )

    status: HypothesisStatus = HypothesisStatus.PROPOSED
    generated_by: str = Field(default="root_cause", description="Agent name that produced this")

    @field_validator("evidence_ids")
    @classmethod
    def must_cite_at_least_one_piece_of_evidence(cls, v: list[UUID]) -> list[UUID]:
        if not v:
            raise ValueError(
                "A hypothesis must cite at least one evidence id — "
                "unsupported hypotheses are not valid domain objects "
                "(see ADR-004)"
            )
        return v
