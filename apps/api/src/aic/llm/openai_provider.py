"""Real OpenAI-backed provider. Not exercised by the test suite or `make
demo` (see ADR-0002/0007 — mock-first, no paid API required) — this is the
"swap it in" half of the provider abstraction, wired but unverified against
a live key in CI. Uses Structured Outputs (`response_format=json_schema`)
so `generate_structured` gets a schema-validated response directly from the
API rather than best-effort JSON parsing of free text.
"""

from __future__ import annotations

import json
from typing import Any, TypeVar

from openai import AsyncOpenAI
from pydantic import BaseModel

from aic.core.exceptions import LLMMalformedOutputError, LLMTimeoutError
from aic.llm.base import LLMProvider, LLMResponse, LLMUsage

T = TypeVar("T", bound=BaseModel)


class OpenAIProvider(LLMProvider):
    def __init__(self, *, api_key: str, model: str, timeout_seconds: float = 30.0) -> None:
        self._client = AsyncOpenAI(api_key=api_key, timeout=timeout_seconds)
        self._model = model

    async def generate(self, prompt: str, *, system: str | None = None) -> LLMResponse:
        messages: list[Any] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        try:
            response = await self._client.chat.completions.create(
                model=self._model, messages=messages
            )
        except TimeoutError as exc:
            raise LLMTimeoutError(f"OpenAI request timed out: {exc}") from exc

        choice = response.choices[0]
        usage = response.usage
        return LLMResponse(
            content=choice.message.content or "",
            usage=LLMUsage(
                prompt_tokens=usage.prompt_tokens if usage else 0,
                completion_tokens=usage.completion_tokens if usage else 0,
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
        messages: list[Any] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        schema = response_model.model_json_schema()
        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": response_model.__name__,
                        "schema": schema,
                        "strict": True,
                    },
                },
            )
        except TimeoutError as exc:
            raise LLMTimeoutError(f"OpenAI request timed out: {exc}") from exc

        choice = response.choices[0]
        raw = choice.message.content or "{}"
        try:
            parsed = response_model.model_validate(json.loads(raw))
        except (json.JSONDecodeError, ValueError) as exc:
            raise LLMMalformedOutputError("openai", str(exc)) from exc

        usage = response.usage
        return parsed, LLMUsage(
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )

    async def healthcheck(self) -> bool:
        try:
            await self._client.models.list()
            return True
        except Exception:  # noqa: BLE001 — healthcheck reports, never raises
            return False
