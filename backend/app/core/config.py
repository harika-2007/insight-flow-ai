"""Typed, environment-driven application configuration.

Nothing in the codebase reads ``os.environ`` directly: every setting is declared
here so that missing or invalid configuration fails fast at startup.
"""

from __future__ import annotations

import json
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Environment(StrEnum):
    """Deployment environments. Behaviour switches must reference this enum."""

    development = "development"
    test = "test"
    staging = "staging"
    production = "production"


class Settings(BaseSettings):
    """Complete runtime configuration.

    Values are resolved in this order: explicit constructor arguments,
    process environment, then ``backend/.env`` and the repository ``.env``.
    """

    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Application -------------------------------------------------------
    app_name: str = "InsightFlow AI"
    app_version: str = "0.1.0"
    environment: Environment = Environment.development
    debug: bool = False
    api_prefix: str = "/api"
    log_level: str = "INFO"
    # Currency label reported with monetary analytics; amounts are stored as
    # currency-free numerics, so this is presentation metadata only.
    reporting_currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # --- Database ----------------------------------------------------------
    database_url: str | None = None
    database_echo: bool = False

    # --- LLM provider layer ------------------------------------------------
    # Business logic depends on the provider interface, never on a vendor SDK.
    llm_provider: Literal["gemini"] = "gemini"
    gemini_api_key: SecretStr | None = None
    llm_model: str = "gemini-3.5-flash-lite"
    llm_timeout_seconds: float = Field(default=60.0, gt=0, le=300)

    # --- Vector store (RAG) ------------------------------------------------
    qdrant_url: str | None = None
    qdrant_api_key: SecretStr | None = None
    qdrant_collection: str = "insightflow_documents"

    # --- Knowledge (RAG) ---------------------------------------------------
    # Embeddings are computed by a provider behind ``EmbeddingProvider``. The
    # ``local-hash`` backend is deterministic lexical hashing (no network, no
    # credential): it keeps the whole pipeline runnable in development, and the
    # API reports which backend produced the vectors.
    embedding_provider: Literal["gemini", "local-hash"] = "gemini"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = Field(default=768, ge=64, le=3072)
    embedding_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    knowledge_chunk_size: int = Field(default=900, ge=200, le=4000)
    knowledge_chunk_overlap: int = Field(default=150, ge=0, le=2000)
    knowledge_max_upload_bytes: int = Field(
        default=10 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024
    )
    knowledge_default_top_k: int = Field(default=5, ge=1, le=20)
    knowledge_max_top_k: int = Field(default=10, ge=1, le=50)
    knowledge_score_threshold: float = Field(default=0.3, ge=0.0, le=1.0)
    knowledge_history_limit: int = Field(default=25, ge=1, le=200)

    # --- Read-only SQL guard ----------------------------------------------
    # ``SQL_DATABASE_URL`` should point at a PostgreSQL role that only holds
    # SELECT grants. The app never writes business data over that connection.
    sql_database_url: str | None = None
    sql_default_row_limit: int = Field(default=100, ge=1, le=1000)
    sql_max_rows: int = Field(default=200, ge=1, le=5000)
    sql_statement_timeout_ms: int = Field(default=5000, ge=100, le=60_000)
    sql_history_limit: int = Field(default=25, ge=1, le=200)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> Any:
        """Accept a JSON array or a comma-separated string."""
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                return json.loads(raw)
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        return value

    @field_validator("database_url", "sql_database_url", "qdrant_url", mode="before")
    @classmethod
    def _blank_database_url_is_unset(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("gemini_api_key", "qdrant_api_key", mode="before")
    @classmethod
    def _blank_secret_is_unset(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("database_url", "sql_database_url")
    @classmethod
    def _require_async_driver(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return None
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError(
                f"{(info.field_name or 'database_url').upper()} must use the async driver: "
                "postgresql+asyncpg://user:pass@host/db"
            )
        return value

    @model_validator(mode="after")
    def _row_limits_are_consistent(self) -> Settings:
        if self.sql_default_row_limit > self.sql_max_rows:
            raise ValueError("SQL_DEFAULT_ROW_LIMIT must be less than or equal to SQL_MAX_ROWS")
        if self.knowledge_chunk_overlap >= self.knowledge_chunk_size:
            raise ValueError(
                "KNOWLEDGE_CHUNK_OVERLAP must be smaller than KNOWLEDGE_CHUNK_SIZE"
            )
        if self.knowledge_default_top_k > self.knowledge_max_top_k:
            raise ValueError(
                "KNOWLEDGE_DEFAULT_TOP_K must be less than or equal to KNOWLEDGE_MAX_TOP_K"
            )
        return self

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.production

    @property
    def database_configured(self) -> bool:
        return self.database_url is not None

    @property
    def llm_configured(self) -> bool:
        """True only when a provider credential is actually present."""
        return self.gemini_api_key is not None and bool(
            self.gemini_api_key.get_secret_value().strip()
        )

    @property
    def embedding_provider_resolved(self) -> str:
        """The embedding backend that will actually run.

        Gemini embeddings use the same credential as generation. Without one the
        pipeline falls back to deterministic lexical hashing, which is reported
        to clients rather than silently pretending to be a semantic model.
        """
        if self.embedding_provider == "gemini" and self.llm_configured:
            return "gemini"
        return "local-hash"

    @property
    def vector_store_configured(self) -> bool:
        """True when a Qdrant endpoint is configured."""
        return self.qdrant_url is not None

    @property
    def sql_readonly_role_configured(self) -> bool:
        """True when generated SQL runs over a dedicated (read-only) connection."""
        return self.sql_database_url is not None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance (cached)."""
    return Settings()
