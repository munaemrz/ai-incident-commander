"""Tests for the generic mock-provider mechanism (dispatch + failure
injection) — see ADR-0007. Scenario-specific reasoning heuristics are
tested separately in tests/unit/test_demo_reasoning.py."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from aic.core.exceptions import LLMMalformedOutputError, LLMTimeoutError
from aic.llm.mock import MockLLMProvider


class _Ping(BaseModel):
    value: str


class _Pong(BaseModel):
    value: str


def _handle_ping(context: dict[str, object]) -> _Ping:
    return _Ping(value=str(context.get("echo", "default")))


class TestMockLLMProvider:
    async def test_generate_returns_deterministic_response(self) -> None:
        provider = MockLLMProvider()
        response = await provider.generate("hello")
        assert response.content
        assert response.usage.prompt_tokens >= 0

    async def test_generate_structured_dispatches_by_response_model(self) -> None:
        provider = MockLLMProvider(handlers={_Ping: _handle_ping})
        result, usage = await provider.generate_structured("prompt", _Ping, context={"echo": "hi"})
        assert result == _Ping(value="hi")
        assert usage.completion_tokens >= 0

    async def test_generate_structured_raises_for_unregistered_model(self) -> None:
        provider = MockLLMProvider(handlers={_Ping: _handle_ping})
        with pytest.raises(LLMMalformedOutputError, match="_Pong"):
            await provider.generate_structured("prompt", _Pong, context={})

    async def test_generate_structured_raises_if_handler_returns_wrong_type(self) -> None:
        def bad_handler(context: dict[str, object]) -> _Pong:
            return _Pong(value="wrong type")

        provider = MockLLMProvider(handlers={_Ping: bad_handler})
        with pytest.raises(LLMMalformedOutputError):
            await provider.generate_structured("prompt", _Ping, context={})

    async def test_timeout_injection(self) -> None:
        provider = MockLLMProvider(raise_timeout=True)
        with pytest.raises(LLMTimeoutError):
            await provider.generate("prompt")
        with pytest.raises(LLMTimeoutError):
            await provider.generate_structured("prompt", _Ping, context={})

    async def test_error_injection(self) -> None:
        provider = MockLLMProvider(raise_error=RuntimeError("boom"))
        with pytest.raises(RuntimeError, match="boom"):
            await provider.generate("prompt")

    async def test_healthcheck_always_true(self) -> None:
        provider = MockLLMProvider()
        assert await provider.healthcheck() is True
