"""Strictly typed Pydantic v2 contracts for adjudication decisions, plans, and payloads."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from veritas_claims_rag_mcp.models.claims import ClauseCitation
from veritas_claims_rag_mcp.models.enums import ActionType, TrafficLightTier


class PayoutCalculation(BaseModel):
    """Deterministic payout breakdown computed by PayoutCalculator."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    claimed_amount_usd: float = Field(ge=0.0)
    coverage_limit_usd: float = Field(ge=0.0)
    deductible_usd: float = Field(ge=0.0)
    coinsurance_pct: float = Field(default=1.0, gt=0.0, le=1.0)
    net_payout_usd: float = Field(ge=0.0)


class RollbackPlan(BaseModel):
    """Deterministic rollback and human escalation procedure."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    action_type: ActionType
    escalation_target: str = Field(min_length=1)
    steps: tuple[str, ...] = Field(min_length=1)
    sla_hours: int = Field(ge=1)


class ExecutionPayload(BaseModel):
    """Deterministic execution payload unconditionally overwritten by GuardrailEngine."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    payout_calculation: PayoutCalculation
    adjudication_notice: str = Field(min_length=1)
    pii_redaction_summary: dict[str, int] = Field(default_factory=dict)
    clause_citations: tuple[ClauseCitation, ...] = ()
    rollback: RollbackPlan


class AdjudicationDecision(BaseModel):
    """Structured reasoning output prior to plan sealing."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    claim_id: str = Field(min_length=1)
    action_type: ActionType
    risk_score: int = Field(ge=1, le=5)
    tier: TrafficLightTier
    rationale: str = Field(min_length=1)
    citation_confidence: float = Field(ge=0.0, le=1.0)
    mitigations: tuple[str, ...] = ()
    quarantined: bool = False
    quarantine_reason: str | None = None


class AdjudicationPlan(BaseModel):
    """Cryptographically sealable adjudication plan with anti-replay TTL <= 300s."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    plan_id: str = Field(min_length=1)
    claim_id: str = Field(min_length=1)
    action_type: ActionType
    risk_score: int = Field(ge=1, le=5)
    tier: TrafficLightTier
    tier_color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    quarantined: bool = False
    quarantine_reason: str | None = None
    issued_at: datetime
    expires_at: datetime
    execution_payload: ExecutionPayload
    plan_digest: str = ""
    plan_signature: str = ""

    @model_validator(mode="after")
    def validate_anti_replay_timestamps(self) -> AdjudicationPlan:
        """Enforce timezone-aware UTC timestamps and strict TTL <= 300 seconds."""
        if self.issued_at.tzinfo is None or self.expires_at.tzinfo is None:
            raise ValueError("issued_at and expires_at must be timezone-aware UTC datetimes.")
        issued_utc = self.issued_at.astimezone(UTC)
        expires_utc = self.expires_at.astimezone(UTC)
        ttl_seconds = (expires_utc - issued_utc).total_seconds()
        if ttl_seconds <= 0 or ttl_seconds > 300:
            raise ValueError(
                f"AdjudicationPlan TTL must be in (0, 300] seconds; got {ttl_seconds}."
            )
        return self
