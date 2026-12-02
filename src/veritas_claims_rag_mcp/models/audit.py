"""Strictly typed Pydantic v2 contracts for immutable audit ledger events."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from veritas_claims_rag_mcp.models.enums import ActionType, EngineSource, TrafficLightTier


class AuditEvent(BaseModel):
    """Immutable audit ledger record for an adjudication event."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: str = Field(min_length=1)
    plan_id: str = Field(min_length=1)
    claim_id: str = Field(min_length=1)
    action_type: ActionType
    tier: TrafficLightTier
    risk_score: int = Field(ge=1, le=5)
    quarantined: bool
    engine_used: EngineSource
    plan_digest: str
    timestamp_utc: datetime
    details: dict[str, str] = Field(default_factory=dict)

    @field_validator("timestamp_utc")
    @classmethod
    def ensure_utc_aware(cls, value: datetime) -> datetime:
        """Ensure timestamp_utc is timezone-aware and normalized to UTC."""
        if value.tzinfo is None:
            raise ValueError("timestamp_utc must be timezone-aware.")
        return value.astimezone(UTC)
