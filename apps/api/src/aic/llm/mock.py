"""A deterministic, failure-injecting mock provider. See ADR-0007.

Requires no API key and costs nothing, so the full test suite and
`make demo` run without paid API access. Structured calls are dispatched by
`response_model` type to a registered handler — a plain function that
builds a valid response from `context` (the same structured data an agent
also serialized into its prompt text, so a real provider and the mock see
equivalent information, just through different channels). The handlers
themselves — the actual "reasoning" the demo exercises — live in
`aic.agents.demo_reasoning`, not here; this module only owns the dispatch
mechanism and failure injection.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel

from aic.core.exceptions import LLMMalformedOutputError, LLMTimeoutError
from aic.llm.base import LLMProvider, LLMResponse, LLMUsage

T = TypeVar("T", bound=BaseModel)

Handler = Callable[[dict[str, Any]], BaseModel]


class MockLLMProvider(LLMProvider):
    def __init__(
        self,
        *,
        handlers: dict[type[BaseModel], Handler] | None = None,
        raise_timeout: bool = False,
        raise_error: Exception | None = None,
    ) -> None:
        self._handlers = handlers or {}
        self._raise_timeout = raise_timeout
        self._raise_error = raise_error

    async def generate(self, prompt: str, *, system: str | None = None) -> LLMResponse:
        if self._raise_timeout:
            raise LLMTimeoutError("mock provider: simulated timeout")
        if self._raise_error:
            raise self._raise_error
        return LLMResponse(
            content="[mock] acknowledged",
            usage=LLMUsage(prompt_tokens=len(prompt) // 4, completion_tokens=4),
        )

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> tuple[T, LLMUsage]:
        if self._raise_timeout:
            raise LLMTimeoutError("mock provider: simulated timeout")
        if self._raise_error:
            raise self._raise_error

        handler = self._handlers.get(response_model)
        if handler is None:
            raise LLMMalformedOutputError(
                "mock", f"no mock handler registered for {response_model.__name__}"
            )

        result = handler(context or {})
        if not isinstance(result, response_model):
            raise LLMMalformedOutputError(
                "mock",
                f"handler for {response_model.__name__} returned {type(result).__name__}",
            )

        usage = LLMUsage(
            prompt_tokens=len(prompt) // 4,
            completion_tokens=len(result.model_dump_json()) // 4,
        )
        return result, usage

    async def healthcheck(self) -> bool:
        return True
