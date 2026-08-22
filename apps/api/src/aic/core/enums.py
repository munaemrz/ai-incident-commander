"""Domain enums shared across the whole backend.

Kept in one module (rather than scattered per-domain-file) because these are
the vocabulary every layer — API schemas, SQLAlchemy models, LangGraph state,
agent code — must agree on bit-for-bit. A single source avoids the classic
bug where the API accepts a string the DB CHECK constraint rejects.
"""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    """RBAC roles. Ordered least → most privileged; see aic.auth.rbac for the
    permission matrix each role maps to."""

    VIEWER = "viewer"
    RESPONDER = "responder"
    INCIDENT_COMMANDER = "incident_commander"
    ADMIN = "admin"


class IncidentSeverity(StrEnum):
    SEV1 = "sev1"  # full outage / critical revenue impact
    SEV2 = "sev2"  # major functionality degraded
    SEV3 = "sev3"  # minor, contained impact
    SEV4 = "sev4"  # cosmetic / no user impact


class IncidentStatus(StrEnum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    MITIGATED = "mitigated"
    RESOLVED = "resolved"
    CLOSED = "closed"


class InvestigationStatus(StrEnum):
    """Lifecycle of a single investigation run (one incident can have more
    than one, e.g. a re-investigation after new evidence appears)."""

    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class EvidenceSourceType(StrEnum):
    LOG = "log"
    METRIC = "metric"
    TRACE = "trace"
    DEPLOYMENT = "deployment"
    ALERT = "alert"
    RUNBOOK = "runbook"


class HypothesisStatus(StrEnum):
    PROPOSED = "proposed"
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    CONFIRMED = "confirmed"


class ActionType(StrEnum):
    ROLLBACK_DEPLOYMENT = "rollback_deployment"
    RESTART_SERVICE = "restart_service"
    SCALE_SERVICE = "scale_service"


class ActionRisk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ActionStatus(StrEnum):
    """See ADR-007 (human-in-the-loop remediation) for the full transition
    table this backs."""

    PROPOSED = "proposed"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ActorType(StrEnum):
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class AgentName(StrEnum):
    SUPERVISOR = "supervisor"
    TRIAGE = "triage"
    LOGS = "logs"
    METRICS = "metrics"
    TRACE = "trace"
    DEPLOYMENT = "deployment"
    ROOT_CAUSE = "root_cause"
    REMEDIATION = "remediation"
