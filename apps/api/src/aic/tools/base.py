"""The tool layer's core contract. See ADR-0006 for why this exists as a
hard boundary: agents never import a provider or call infrastructure
directly — they call `ToolRegistry.execute`, which is the only thing that
knows about providers, timeouts, and permissions.

Every tool takes a typed `input_model`, runs against a `Provider`
(never a raw API/DB client), and returns `Evidence` — the same domain object
hypotheses cite (ADR-0004). A tool call's *outcome* (success/error/timeout)
is always a `ToolResult`, never a raised exception for expected failure
modes — see the docstring on `ToolRegistry.execute` for exactly which
failures raise vs. which become a `ToolResult`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from aic.core.enums import AgentName
from aic.domain.evidence import Evidence


class ToolContext(BaseModel):
    """Identifies *who* is calling a tool and *why* — threaded through to
    every `Evidence` a tool call produces (`collected_by`, `tool_call_id`)."""

    tool_call_id: UUID
    agent: AgentName
    incident_id: UUID
    investigation_id: UUID | None = None


class ToolResult(BaseModel):
    """The durable outcome of one tool invocation. `ToolCallRecord`
    (aic.domain.investigation_state) is this, minus the `evidence` payload
    itself — the record kept in `InvestigationState` references evidence by
    id; this is the richer, transient return value `ToolRegistry.execute`
    hands back to its caller."""

    tool_call_id: UUID
    tool_name: str
    agent: AgentName
    status: Literal["success", "error", "timeout"]
    duration_ms: float
    evidence: list[Evidence] = []
    error: str | None = None


class Tool(ABC):
    """Base class for one callable capability. Subclasses are thin —
    they validate/shape arguments and translate a `Provider`'s response into
    `Evidence`; they never talk to a real backend themselves (that's the
    `Provider`'s job) and never handle their own timeouts (that's
    `ToolRegistry`'s job)."""

    name: str
    description: str
    input_model: type[BaseModel]

    @abstractmethod
    async def call(self, params: BaseModel, context: ToolContext) -> list[Evidence]:
        """Run the tool and return the evidence it produced. Raise
        `aic.core.exceptions.ProviderUnavailableError` for a backend that
        didn't respond — `ToolRegistry` turns that into a `status="error"`
        `ToolResult` rather than letting it propagate as a crash."""
        raise NotImplementedError
