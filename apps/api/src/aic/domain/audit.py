"""Immutable-style audit events. See section 17 of the project brief.

Audit events are append-only domain facts, not logs — they're queried by the
API (`GET /api/v1/audit-events`), not just grepped. Never store raw LLM
chain-of-thought here; `details` holds structured, reviewable facts only
(tool name + args summary, hypothesis id + confidence, approval decision,
etc.).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from aic.core.enums import ActorType


class AuditEvent(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    incident_id: UUID | None = None

    actor_type: ActorType
    actor_id: str = Field(description="user id, agent name, or 'system'")

    event_type: str = Field(
        description="e.g. 'incident.created', 'tool.invoked', 'action.approved'"
    )
    resource_type: str = Field(description="e.g. 'incident', 'evidence', 'hypothesis', 'action'")
    resource_id: str

    details: dict[str, Any] = Field(default_factory=dict)


class AuditEventType:
    """String constants for event_type — avoids typos scattered across
    call sites while keeping the field itself a plain string (queryable,
    extensible without a migration)."""

    INCIDENT_CREATED = "incident.created"
    INVESTIGATION_STARTED = "investigation.started"
    AGENT_STARTED = "agent.started"
    AGENT_COMPLETED = "agent.completed"
    AGENT_FAILED = "agent.failed"
    TOOL_INVOKED = "tool.invoked"
    TOOL_FAILED = "tool.failed"
    EVIDENCE_COLLECTED = "evidence.collected"
    HYPOTHESIS_GENERATED = "hypothesis.generated"
    ACTION_RECOMMENDED = "action.recommended"
    APPROVAL_REQUESTED = "approval.requested"
    ACTION_APPROVED = "action.approved"
    ACTION_REJECTED = "action.rejected"
    ACTION_EXECUTED = "action.executed"
    ACTION_EXECUTION_FAILED = "action.execution_failed"
    INVESTIGATION_COMPLETED = "investigation.completed"
    INVESTIGATION_FAILED = "investigation.failed"
    INVESTIGATION_INSUFFICIENT_EVIDENCE = "investigation.insufficient_evidence"
