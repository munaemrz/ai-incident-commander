"""Dependencies every agent node needs, bound once when the graph is built
(`aic.agents.graph.build_investigation_graph`) and closed over by each node
function — not threaded through LangGraph's `config`/`configurable`
machinery, which would work but adds indirection for no benefit here since
these dependencies never change mid-run."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from aic.core.config import Settings
from aic.llm.base import LLMProvider
from aic.tools.registry import ToolRegistry


def _real_clock() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class AgentDeps:
    tool_registry: ToolRegistry
    llm: LLMProvider
    settings: Settings
    # Injectable "what time is it" — real wall-clock by default. Nodes that
    # construct a time window (triage, and the initial state) call this
    # instead of `datetime.now(UTC)` directly, so tests can pin it to the
    # same fixed instant the demo tool providers' `anchor` uses. Without
    # this, a node computing a real "now" while providers serve data
    # relative to a fixed historical `anchor` silently produces a time
    # window that never overlaps the seeded evidence.
    now: Callable[[], datetime] = field(default=_real_clock)
