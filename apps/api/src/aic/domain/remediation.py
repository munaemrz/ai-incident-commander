"""RemediationAction: the only unit of "the system changes something".

An agent may only ever *propose* one of these. Moving it from PROPOSED to
EXECUTING requires passing through PENDING_APPROVAL and an explicit human
APPROVED decision — enforced by `aic.remediation.state_machine`, not by
convention. See ADR-003 (why LLMs cannot directly execute remediation) and
ADR-007 (human-in-the-loop remediation).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from aic.core.enums import ActionRisk, ActionStatus, ActionType


class RemediationAction(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    incident_id: UUID
    hypothesis_id: UUID = Field(description="The root-cause hypothesis this action addresses")

    action_type: ActionType
    target_service: str
    parameters: dict[str, Any] = Field(
        default_factory=dict, description="Typed per action_type by aic.remediation.executor"
    )

    reason: str = Field(min_length=1, description="Why this action is recommended")
    risk: ActionRisk
    supporting_evidence_ids: list[UUID] = Field(default_factory=list)

    status: ActionStatus = ActionStatus.PROPOSED
    recommended_by: str = Field(default="remediation")

    approved_by: str | None = None
    approved_at: datetime | None = None
    rejected_by: str | None = None
    rejected_at: datetime | None = None
    rejection_reason: str | None = None

    executed_at: datetime | None = None
    execution_result: str | None = None

    version: int = Field(default=0, description="Optimistic-lock version")
