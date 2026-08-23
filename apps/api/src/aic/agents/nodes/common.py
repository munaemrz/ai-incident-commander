"""Small conversions shared by every node — kept out of the individual node
modules so each one only contains agent-specific logic."""

from __future__ import annotations

from aic.core.enums import AgentName
from aic.domain.investigation_state import TokenUsage, ToolCallRecord
from aic.llm.base import LLMUsage
from aic.tools.base import ToolResult


def tool_result_to_record(result: ToolResult, agent: AgentName, tool_name: str) -> ToolCallRecord:
    return ToolCallRecord(
        id=result.tool_call_id,
        agent=agent,
        tool_name=tool_name,
        status=result.status,
        duration_ms=result.duration_ms,
        evidence_ids=[e.id for e in result.evidence],
        error=result.error,
    )


def usage_to_token_usage(usage: LLMUsage) -> TokenUsage:
    return TokenUsage(prompt_tokens=usage.prompt_tokens, completion_tokens=usage.completion_tokens)
