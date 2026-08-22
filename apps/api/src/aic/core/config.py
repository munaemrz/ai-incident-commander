"""Application configuration, loaded once from environment variables / .env.

A single `Settings` object, injected via FastAPI's dependency system
(`aic.api.dependencies.get_settings`) rather than imported as a module-level
global everywhere — keeps tests able to override config without monkeypatching
module state.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    jwt_secret_key: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    database_url: str = "postgresql+asyncpg://aic:aic@localhost:5432/aic"
    redis_url: str = "redis://localhost:6379/0"

    llm_provider: Literal["mock", "openai", "anthropic"] = "mock"
    llm_model: str = "gpt-4o-mini"
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None

    max_investigation_iterations: int = Field(default=12, ge=1, le=50)
    max_tool_calls_per_investigation: int = Field(default=40, ge=1, le=200)
    investigation_timeout_seconds: int = Field(default=180, ge=1)

    otel_service_name: str = "aic-api"
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_traces_enabled: bool = True

    prometheus_url: str = "http://localhost:9090"
    loki_url: str = "http://localhost:3100"
    tempo_url: str = "http://localhost:3200"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_test(self) -> bool:
        return self.environment == "test"


@lru_cache
def get_settings() -> Settings:
    """Process-wide cached settings singleton. Tests that need different
    config construct `Settings(...)` directly instead of relying on this
    cache."""
    return Settings()
