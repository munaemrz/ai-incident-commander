"""Selects an `LLMProvider` from `Settings.llm_provider`. The only place in
the codebase that knows all three concrete provider classes exist — agents
and the graph only ever see `LLMProvider`."""

from __future__ import annotations

from aic.core.config import Settings
from aic.llm.base import LLMProvider
from aic.llm.mock import MockLLMProvider


def get_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockLLMProvider()

    if settings.llm_provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("LLM_PROVIDER=openai requires OPENAI_API_KEY to be set")
        from aic.llm.openai_provider import OpenAIProvider

        return OpenAIProvider(api_key=settings.openai_api_key, model=settings.llm_model)

    if settings.llm_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise ValueError("LLM_PROVIDER=anthropic requires ANTHROPIC_API_KEY to be set")
        from aic.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(api_key=settings.anthropic_api_key, model=settings.llm_model)

    raise ValueError(f"Unknown LLM_PROVIDER: {settings.llm_provider}")
