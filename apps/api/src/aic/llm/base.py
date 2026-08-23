"""LLM provider abstraction. See ADR-0007.

Every agent talks to exactly this interface — never an OpenAI/Anthropic SDK
directly — so the provider backing "reasoning" can be swapped (mock for
tests and the demo, a real vendor for actual use) without touching agent
code. `generate_structured` is the primary interface real agents use: it
returns a validated instance of the caller's own Pydantic response model,
never a raw string the caller has to parse itself.

`context` on `generate_structured` is a deliberate seam: real providers
ignore it (the same information is already serialized into `prompt` as
text, the way a real model actually receives it); `MockLLMProvider` uses it
directly instead of re-parsing its own prompt text back out — see
aic.llm.mock and ADR-0007 for why that's not a shortcut that weakens the
abstraction.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0


class LLMResponse(BaseModel):
    content: str
    usage: LLMUsage


class LLMProvider(ABC):
    @abstractmethod
    async def generate(self, prompt: str, *, system: str | None = None) -> LLMResponse:
        raise NotImplementedError

    @abstractmethod
    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> tuple[T, LLMUsage]:
        """Returns `(validated_response, usage)`. Raises
        `aic.core.exceptions.LLMTimeoutError` or `LLMMalformedOutputError`
        for the failure modes agents are expected to handle — see
        `aic.agents` node implementations for how a malformed/timed-out
        call degrades a single agent rather than the whole investigation.
        """
        raise NotImplementedError

    @abstractmethod
    async def healthcheck(self) -> bool:
        raise NotImplementedError
