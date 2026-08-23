"""Real-time investigation events — section 13 of the project brief.
Deliberately concise: `data` carries structured facts (a tool name, an
evidence summary, a confidence score), never raw LLM prompts or
chain-of-thought. `agent.started` is not in this list — see the build
journal for why: LangGraph's streaming only reports a node's *result*, and
faking a "started" timestamp identical to "completed" would be less honest
than just not claiming it.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class InvestigationEventType:
    INVESTIGATION_STARTED = "investigation.started"
    TOOL_CALLED = "tool.called"
    EVIDENCE_DISCOVERED = "evidence.discovered"
    AGENT_COMPLETED = "agent.completed"
    AGENT_FAILED = "agent.failed"
    HYPOTHESIS_GENERATED = "hypothesis.generated"
    ACTION_RECOMMENDED = "action.recommended"
    INVESTIGATION_COMPLETED = "investigation.completed"
    INVESTIGATION_INSUFFICIENT_EVIDENCE = "investigation.insufficient_evidence"
    INVESTIGATION_FAILED = "investigation.failed"


class InvestigationEvent(BaseModel):
    event_type: str
    incident_id: UUID
    investigation_id: UUID
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    data: dict[str, Any] = Field(default_factory=dict)
