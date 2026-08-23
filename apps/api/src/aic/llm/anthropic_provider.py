"""Real Anthropic-backed provider. Same caveat as aic.llm.openai_provider —
not exercised by the test suite or `make demo`, wired but unverified
against a live key in CI. Structured output is implemented via forced
tool-use: the response model's JSON schema becomes a single tool's input
schema, `tool_choice` forces the model to call it, and the tool call's
`input` is the validated response — Anthropic's models don't have a
first-class "structured output" mode, but forced single-tool-use is the
standard, reliable way to get schema-shaped output from them.
"""

from __future__ import annotations

from typing import Any, TypeVar

from anthropic import AsyncAnthropic
from pydantic import BaseModel

from aic.core.exceptions import LLMMalformedOutputError, LLMTimeoutError
from aic.llm.base import LLMProvider, LLMResponse, LLMUsage

T = TypeVar("T", bound=BaseModel)


class AnthropicProvider(LLMProvider):
    def __init__(self, *, api_key: str, model: str, timeout_seconds: float = 30.0) -> None:
        self._client = AsyncAnthropic(api_key=api_key, timeout=timeout_seconds)
        self._model = model

    async def generate(self, prompt: str, *, system: str | None = None) -> LLMResponse:
        try:
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=1024,
                system=system or "",
                messages=[{"role": "user", "content": prompt}],
            )
        except TimeoutError as exc:
            raise LLMTimeoutError(f"Anthropic request timed out: {exc}") from exc

        text = "".join(block.text for block in response.content if block.type == "text")
        return LLMResponse(
            content=text,
            usage=LLMUsage(
                prompt_tokens=response.usage.input_tokens,
                completion_tokens=response.usage.output_tokens,
            ),
        )

    async def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        system: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> tuple[T, LLMUsage]:
        tool_name = response_model.__name__
        schema = response_model.model_json_schema()

        try:
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=1024,
                system=system or "",
                messages=[{"role": "user", "content": prompt}],
                tools=[
                    {
                        "name": tool_name,
                        "description": f"Return a {tool_name}",
                        "input_schema": schema,
                    }
                ],
                tool_choice={"type": "tool", "name": tool_name},
            )
        except TimeoutError as exc:
            raise LLMTimeoutError(f"Anthropic request timed out: {exc}") from exc

        tool_use = next((b for b in response.content if b.type == "tool_use"), None)
        if tool_use is None:
            raise LLMMalformedOutputError("anthropic", "model did not return a tool_use block")

        try:
            parsed = response_model.model_validate(tool_use.input)
        except ValueError as exc:
            raise LLMMalformedOutputError("anthropic", str(exc)) from exc

        return parsed, LLMUsage(
            prompt_tokens=response.usage.input_tokens,
            completion_tokens=response.usage.output_tokens,
        )

    async def healthcheck(self) -> bool:
        try:
            await self._client.messages.create(
                model=self._model,
                max_tokens=1,
                messages=[{"role": "user", "content": "ping"}],
            )
            return True
        except Exception:  # noqa: BLE001 — healthcheck reports, never raises
            return False
