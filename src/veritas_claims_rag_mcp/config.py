"""Centralized pydantic-settings configuration with fail-closed production checks."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRET_DEFAULTS: frozenset[str] = frozenset(
    {
        "",
        "local-demo-key",
        "local-demo-signing-secret-change-in-prod",
        "local-demo-webhook-secret-change-in-prod",
        "changeme",
        "secret",
        "your-secret-here",
    }
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # AI Reasoning Engines
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL_NAME: str = "gemini-3.8-flash-high"
    GEMINI_THINKING_BUDGET: int = Field(default=2048, ge=0)
    MAX_OUTPUT_TOKENS: int = Field(default=8192, ge=1, le=8192)
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL_NAME: str = "qwen/qwen-2.5-coder-32b-instruct"

    # FinOps & Payload Ceilings
    MAX_PAYLOAD_SIZE_BYTES: int = Field(default=10_485_760, ge=1024, le=10_485_760)
    MAX_SESSION_TOKEN_BUDGET: int = Field(default=500_000, ge=1)
    DAILY_API_COST_LIMIT_USD: float = Field(default=10.00, gt=0.0)

    # Security, Auth & Cryptographic Signing
    ENVIRONMENT: str = "development"
    REQUIRE_AUTH: bool = True
    MCP_API_KEY: str = ""
    PLAN_SIGNING_SECRET: str = ""
    VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET: str = ""

    # Persistence, Concurrency & Server
    DB_PATH: Path = Path("data/veritas_ledger.db")
    AUDIT_LOG_DIR: Path = Path("audit_logs")
    AUDIT_LOG_MAX_RETENTION_DAYS: int = Field(default=30, ge=1)
    AUDIT_LOG_MAX_SIZE_MB: int = Field(default=500, ge=1)
    AUDIT_LOG_MAX_FILE_SIZE_MB: int = Field(default=50, ge=1)
    WAL_CHECKPOINT_THRESHOLD_MB: int = Field(default=50, ge=1)
    FILELOCK_TIMEOUT_SEC: float = Field(default=10.0, gt=0.0)
    PORT: int = Field(default=8080, ge=1, le=65535)

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        """Fail closed on startup if ENVIRONMENT=production has missing or default secrets."""
        if self.ENVIRONMENT.strip().lower() != "production":
            return self

        secrets_to_check: dict[str, str] = {
            "PLAN_SIGNING_SECRET": self.PLAN_SIGNING_SECRET,
            "VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET": self.VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET,
        }
        if self.REQUIRE_AUTH:
            secrets_to_check["MCP_API_KEY"] = self.MCP_API_KEY

        for name, value in secrets_to_check.items():
            normalized = value.strip()
            if normalized in _INSECURE_SECRET_DEFAULTS or len(normalized) < 12:
                raise RuntimeError(
                    f"Fail-closed startup: {name} must be configured with a non-default "
                    f"secret (>= 12 chars) when ENVIRONMENT=production."
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application Settings instance."""
    return Settings()
