"""Domain exception taxonomy.

Every layer below the API raises one of these (never a bare `Exception` or
an infra-specific error type) so `aic.api.errors` has a single, exhaustive
place to map failures to HTTP status codes — routers never need their own
try/except for domain errors.
"""

from __future__ import annotations


class AICError(Exception):
    """Base for every domain exception. Never raised directly."""


# --- Not found ---


class NotFoundError(AICError):
    """A referenced resource does not exist."""


class IncidentNotFoundError(NotFoundError):
    def __init__(self, incident_id: str) -> None:
        self.incident_id = incident_id
        super().__init__(f"Incident {incident_id} not found")


class ActionNotFoundError(NotFoundError):
    def __init__(self, action_id: str) -> None:
        self.action_id = action_id
        super().__init__(f"Remediation action {action_id} not found")


# --- Authorization ---


class AuthorizationError(AICError):
    """The authenticated actor lacks permission for the attempted operation."""

    def __init__(self, required_permission: str) -> None:
        self.required_permission = required_permission
        super().__init__(f"Missing required permission: {required_permission}")


class AuthenticationError(AICError):
    """No valid credentials were presented."""


# --- Concurrency ---


class ConcurrencyConflictError(AICError):
    """Optimistic-lock version mismatch: someone else wrote first."""

    def __init__(self, resource: str, resource_id: str) -> None:
        super().__init__(f"{resource} {resource_id} was modified concurrently; reload and retry")


# --- State transitions ---


class InvalidStateTransitionError(AICError):
    def __init__(self, resource: str, from_state: str, to_state: str) -> None:
        self.from_state = from_state
        self.to_state = to_state
        super().__init__(f"Cannot transition {resource} from {from_state} to {to_state}")


class ActionNotApprovableError(InvalidStateTransitionError):
    """Raised when approve/reject is attempted on an action that is not
    PENDING_APPROVAL (already decided, or not yet proposed)."""


# --- Tools / providers ---


class ToolError(AICError):
    """Base for tool-layer failures. See ADR on tool result semantics:
    lookup/validation failures raise (caller/agent made a mistake);
    execution failures (timeout, provider unavailable) are returned as a
    structured ToolResult so the calling agent can reason about them —
    they should not silently abort the whole investigation.
    """


class ToolNotFoundError(ToolError):
    def __init__(self, tool_name: str) -> None:
        super().__init__(f"Unknown tool: {tool_name}")


class ToolPermissionError(ToolError):
    def __init__(self, agent: str, tool_name: str) -> None:
        super().__init__(f"Agent '{agent}' is not permitted to call tool '{tool_name}'")


class ToolValidationError(ToolError):
    def __init__(self, tool_name: str, detail: str) -> None:
        super().__init__(f"Invalid arguments for tool '{tool_name}': {detail}")


class ProviderUnavailableError(AICError):
    """A telemetry backend (logs/metrics/traces/deployments/runbooks) did not
    respond within its timeout, or returned an error. Recoverable — the
    agent should treat the evidence as unavailable, not crash."""

    def __init__(self, provider: str, detail: str) -> None:
        self.provider = provider
        super().__init__(f"Provider '{provider}' unavailable: {detail}")


# --- LLM ---


class LLMError(AICError):
    """Base for LLM-provider failures."""


class LLMTimeoutError(LLMError):
    pass


class LLMMalformedOutputError(LLMError):
    """Structured output failed schema validation after all retries."""

    def __init__(self, agent: str, detail: str) -> None:
        super().__init__(f"Agent '{agent}' produced malformed structured output: {detail}")


# --- Investigation ---


class InvestigationLoopLimitError(AICError):
    """The LangGraph investigation graph hit its iteration/tool-call/time
    budget before reaching a terminal node. Not a bug — a safety guard; the
    investigation is marked INSUFFICIENT_EVIDENCE rather than looping
    forever or silently timing out."""


# --- Remediation execution ---


class RemediationExecutionError(AICError):
    def __init__(self, action_id: str, detail: str) -> None:
        super().__init__(f"Execution of action {action_id} failed: {detail}")
