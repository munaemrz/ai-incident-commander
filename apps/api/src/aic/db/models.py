"""SQLAlchemy 2.x mapped classes.

Deliberately mirrors `aic.domain` closely but is a separate set of classes —
domain models are the API/agent-facing contract (Pydantic, immutable where it
matters); these are the persistence contract (mutable ORM objects). Keeping
them distinct means a schema-shape change doesn't ripple into agent code, and
vice versa. Repositories in `aic.db.repositories` are the only place that
translates between the two.

All enum columns use `native_enum=False` (VARCHAR + CHECK constraint, not a
Postgres native ENUM type) — adding a new enum value is then a normal
migration instead of an `ALTER TYPE`, and the schema stays portable to SQLite
for fast unit tests.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy import Uuid as SAUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aic.core.enums import (
    ActionRisk,
    ActionStatus,
    ActionType,
    ActorType,
    EvidenceSourceType,
    HypothesisStatus,
    IncidentSeverity,
    IncidentStatus,
    InvestigationStatus,
    Role,
)
from aic.db.base import Base


def _enum(python_enum: type, name: str) -> Enum:
    return Enum(python_enum, name=name, native_enum=False, validate_strings=True)


class UserRecord(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(_enum(Role, "role"))
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)


class IncidentRecord(Base):
    __tablename__ = "incidents"

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[IncidentSeverity] = mapped_column(_enum(IncidentSeverity, "incident_severity"))
    status: Mapped[IncidentStatus] = mapped_column(
        _enum(IncidentStatus, "incident_status"), default=IncidentStatus.OPEN
    )
    affected_services: Mapped[list[str]] = mapped_column(JSON, default=list)
    time_window_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    time_window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_by: Mapped[str] = mapped_column(String(320))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=0)

    investigations: Mapped[list[InvestigationRecord]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )
    evidence: Mapped[list[EvidenceRecord]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )
    hypotheses: Mapped[list[HypothesisRecord]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )
    actions: Mapped[list[RemediationActionRecord]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )


class InvestigationRecord(Base):
    __tablename__ = "investigations"

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"), index=True)
    status: Mapped[InvestigationStatus] = mapped_column(
        _enum(InvestigationStatus, "investigation_status"), default=InvestigationStatus.PENDING
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    investigation_plan: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    iteration_count: Mapped[int] = mapped_column(Integer, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    errors: Mapped[list[str]] = mapped_column(JSON, default=list)

    incident: Mapped[IncidentRecord] = relationship(back_populates="investigations")


class EvidenceRecord(Base):
    __tablename__ = "evidence"

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"), index=True)
    investigation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("investigations.id"), nullable=True, index=True
    )
    source_type: Mapped[EvidenceSourceType] = mapped_column(
        _enum(EvidenceSourceType, "evidence_source_type")
    )
    source_name: Mapped[str] = mapped_column(String(100))
    service: Mapped[str | None] = mapped_column(String(100), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    summary: Mapped[str] = mapped_column(String(1000))
    raw_reference: Mapped[str] = mapped_column(Text)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    collected_by: Mapped[str] = mapped_column(String(50))
    tool_call_id: Mapped[uuid.UUID] = mapped_column(SAUuid)

    incident: Mapped[IncidentRecord] = relationship(back_populates="evidence")


class HypothesisRecord(Base):
    __tablename__ = "hypotheses"
    __table_args__ = (
        CheckConstraint("confidence >= 0.0 AND confidence <= 1.0", name="confidence_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"), index=True)
    investigation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("investigations.id"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    implicated_service: Mapped[str] = mapped_column(String(100))
    evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    supporting_reasoning: Mapped[str] = mapped_column(Text)
    contradicting_evidence: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[HypothesisStatus] = mapped_column(
        _enum(HypothesisStatus, "hypothesis_status"), default=HypothesisStatus.PROPOSED
    )
    generated_by: Mapped[str] = mapped_column(String(50), default="root_cause")

    incident: Mapped[IncidentRecord] = relationship(back_populates="hypotheses")


class RemediationActionRecord(Base):
    __tablename__ = "remediation_actions"

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"), index=True)
    hypothesis_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hypotheses.id"))

    action_type: Mapped[ActionType] = mapped_column(_enum(ActionType, "action_type"))
    target_service: Mapped[str] = mapped_column(String(100))
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    reason: Mapped[str] = mapped_column(Text)
    risk: Mapped[ActionRisk] = mapped_column(_enum(ActionRisk, "action_risk"))
    supporting_evidence_ids: Mapped[list[str]] = mapped_column(JSON, default=list)

    status: Mapped[ActionStatus] = mapped_column(
        _enum(ActionStatus, "action_status"), default=ActionStatus.PROPOSED
    )
    recommended_by: Mapped[str] = mapped_column(String(50), default="remediation")

    approved_by: Mapped[str | None] = mapped_column(String(320), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_by: Mapped[str | None] = mapped_column(String(320), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_result: Mapped[str | None] = mapped_column(Text, nullable=True)

    version: Mapped[int] = mapped_column(Integer, default=0)

    incident: Mapped[IncidentRecord] = relationship(back_populates="actions")


class AuditEventRecord(Base):
    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incidents.id"), nullable=True, index=True
    )
    actor_type: Mapped[ActorType] = mapped_column(_enum(ActorType, "actor_type"))
    actor_id: Mapped[str] = mapped_column(String(200))
    event_type: Mapped[str] = mapped_column(String(100), index=True)
    resource_type: Mapped[str] = mapped_column(String(50))
    resource_id: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
