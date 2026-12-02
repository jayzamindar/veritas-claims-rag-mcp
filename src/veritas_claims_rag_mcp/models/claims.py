"""Strictly typed Pydantic v2 contracts for claim intake, policies, and evidence."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PolicyMetadata(BaseModel):
    """Policy coverage terms and inception metadata."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    policy_id: str = Field(min_length=1)
    policy_type: str = Field(min_length=1)
    policy_active: bool
    coverage_limit_usd: float = Field(ge=0.0, allow_inf_nan=False)
    deductible_usd: float = Field(ge=0.0, allow_inf_nan=False)
    coinsurance_pct: float = Field(default=1.0, gt=0.0, le=1.0, allow_inf_nan=False)
    days_since_policy_inception: int = Field(default=365, ge=0)
    exclusions: tuple[str, ...] = ()


class ClauseCitation(BaseModel):
    """Verbatim policy clause citation grounded in the RAG corpus."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    clause_id: str = Field(min_length=1)
    section: str = Field(min_length=1)
    verbatim_text: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)


class ClaimEvidence(BaseModel):
    """PII-redacted claim supporting document and extracted clause citations."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_id: str = Field(min_length=1)
    document_type: str = Field(min_length=1)
    redacted_text: str
    pii_redacted_count: int = Field(default=0, ge=0)
    citations: tuple[ClauseCitation, ...] = ()


class ClaimIntake(BaseModel):
    """Canonical claim intake contract for adjudication."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    claim_id: str = Field(min_length=1)
    policy: PolicyMetadata
    claimed_amount_usd: float = Field(ge=0.0, allow_inf_nan=False)
    incident_description: str = Field(min_length=1)
    missing_docs: bool = False
    missing_doc_types: tuple[str, ...] = ()
    anomaly_indicator_count: int = Field(default=0, ge=0)
    duplicate_claim_within_days: int | None = Field(default=None, ge=0)
    evidence: tuple[ClaimEvidence, ...] = ()
