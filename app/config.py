from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    qdrant_url: str = "http://qdrant:6333"
    qdrant_api_key: SecretStr = SecretStr("")
    qdrant_collection: str = "club-tiempo-libre-knowledge"
    qdrant_timeout_seconds: float = Field(default=30, gt=0)
    qdrant_search_limit: int = Field(default=5, ge=1, le=20)
    qdrant_score_threshold: float = Field(default=0.35, ge=0, le=1)

    embedding_model: str = "BAAI/bge-m3"
    embedding_device: str = "cpu"
    embedding_dimension: int = Field(default=1_024, gt=0)

    llm_provider: Literal["ollama", "openai", "openai-compatible"] = "ollama"
    llm_model: str = "qwen3"
    llm_base_url: str = "http://ollama:11434"
    llm_api_key: SecretStr = SecretStr("")
    llm_timeout_seconds: float = Field(default=120, gt=0)

    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8_000, ge=1, le=65_535)
    agent_api_key: SecretStr = SecretStr("")
    max_context_chars: int = Field(default=14_000, ge=1_000, le=100_000)

    log_level: str = "INFO"
    environment: Literal["development", "test", "staging", "production"] = "development"

    traefik_host: str = "agent.example.com"
    traefik_entrypoint: str = "web"

    @field_validator("qdrant_url", "llm_base_url")
    @classmethod
    def validate_http_url(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        parsed = urlparse(normalized)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("must be an absolute HTTP or HTTPS URL")
        if parsed.username or parsed.password:
            raise ValueError("must not contain credentials")
        return normalized

    @field_validator(
        "qdrant_collection",
        "embedding_model",
        "embedding_device",
        "llm_model",
        "api_host",
        "traefik_host",
        "traefik_entrypoint",
    )
    @classmethod
    def require_non_empty(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("must not be empty")
        return normalized

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("must be DEBUG, INFO, WARNING, ERROR, or CRITICAL")
        return normalized

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.environment != "production":
            return self
        missing = [
            name
            for name, secret in (
                ("QDRANT_API_KEY", self.qdrant_api_key),
                ("AGENT_API_KEY", self.agent_api_key),
            )
            if not secret.get_secret_value()
        ]
        if missing:
            raise ValueError(f"production requires these secrets: {', '.join(missing)}")
        llm_hostname = urlparse(self.llm_base_url).hostname
        requires_llm_api_key = (
            self.llm_provider == "openai" or llm_hostname == "generativelanguage.googleapis.com"
        )
        if requires_llm_api_key and not self.llm_api_key.get_secret_value():
            raise ValueError("the configured production LLM backend requires LLM_API_KEY")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
