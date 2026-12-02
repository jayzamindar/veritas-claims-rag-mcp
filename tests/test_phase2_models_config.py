"""Phase 2 tests for config.py, Pydantic v2 models, and backward-compatibility shims."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

import veritas_claims_rag_mcp as pkg
from veritas_claims_rag_mcp.config import Settings, get_settings
from veritas_claims_rag_mcp.models import (
    TIER_COLORS,
    VALID_ACTION_TYPES,
    AdjudicationDecision,
    AdjudicationPlan,
    AuditEvent,
    ClaimEvidence,
    ClaimIntake,
    ClauseCitation,
    ExecutionPayload,
    PayoutCalculation,
    PolicyMetadata,
    RollbackPlan,
)


def test_settings_defaults_and_production_fail_closed() -> None:
    """Verify Settings defaults and fail-closed RuntimeError in production."""
    dev_settings = Settings()
    assert dev_settings.GEMINI_MODEL_NAME == "gemini-3.8-flash-high"
    assert dev_settings.MAX_OUTPUT_TOKENS == 8192
    assert dev_settings.MAX_PAYLOAD_SIZE_BYTES == 10_485_760
    assert dev_settings.FILELOCK_TIMEOUT_SEC == 10.0

    with pytest.raises(RuntimeError, match="PLAN_SIGNING_SECRET"):
        Settings(ENVIRONMENT="production")

    with pytest.raises(RuntimeError, match="MCP_API_KEY"):
        Settings(
            ENVIRONMENT="production",
            PLAN_SIGNING_SECRET="prod-signing-secret-value-123",
            VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET="prod-webhook-secret-value-123",
            MCP_API_KEY="local-demo-key",
        )

    prod_ok = Settings(
        ENVIRONMENT="production",
        PLAN_SIGNING_SECRET="prod-signing-secret-value-123",
        VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET="prod-webhook-secret-value-123",
        MCP_API_KEY="prod-api-key-value-123",
    )
    assert prod_ok.ENVIRONMENT == "production"
    assert get_settings() is not None


def test_models_forbid_extra_and_enforce_frozen() -> None:
    """Verify Pydantic v2 extra='forbid' and frozen=True across domain contracts."""
    policy = PolicyMetadata(
        policy_id="POL-001",
        policy_type="auto",
        policy_active=True,
        coverage_limit_usd=10_000.0,
        deductible_usd=500.0,
    )
    assert policy.coinsurance_pct == 1.0

    with pytest.raises(ValidationError):
        policy.policy_active = False

    with pytest.raises(ValidationError):
        PolicyMetadata(
            policy_id="POL-002",
            policy_type="auto",
            policy_active=True,
            coverage_limit_usd=1000.0,
            deductible_usd=100.0,
            unknown_field="x",  # type: ignore[call-arg]
        )

    citation = ClauseCitation(
        clause_id="C-1",
        section="Coverage A",
        verbatim_text="Covers collision damage.",
        confidence=0.95,
    )
    evidence = ClaimEvidence(
        evidence_id="EV-1",
        document_type="police_report",
        redacted_text="Minor fender bender.",
        pii_redacted_count=1,
        citations=(citation,),
    )
    claim = ClaimIntake(
        claim_id="CLM-1",
        policy=policy,
        claimed_amount_usd=2000.0,
        incident_description="Rear-end collision.",
        evidence=(evidence,),
    )
    assert claim.claim_id == "CLM-1"


def test_adjudication_plan_ttl_and_audit_event_utc() -> None:
    """Verify anti-replay TTL <= 300s and UTC awareness on AdjudicationPlan and AuditEvent."""
    now = datetime.now(UTC)
    payout = PayoutCalculation(
        claimed_amount_usd=1500.0,
        coverage_limit_usd=10_000.0,
        deductible_usd=500.0,
        coinsurance_pct=1.0,
        net_payout_usd=1000.0,
    )
    rollback = RollbackPlan(
        action_type="APPROVE_STANDARD_PAYOUT",
        escalation_target="Claims Operations Ledger",
        steps=("Hold batch",),
        sla_hours=24,
    )
    payload = ExecutionPayload(
        payout_calculation=payout,
        adjudication_notice="Approved",
        pii_redaction_summary={"total_redacted": 0},
        clause_citations=(),
        rollback=rollback,
    )

    plan = AdjudicationPlan(
        plan_id="plan-1",
        claim_id="CLM-1",
        action_type="APPROVE_STANDARD_PAYOUT",
        risk_score=1,
        tier="GREEN",
        tier_color=TIER_COLORS["GREEN"],
        issued_at=now,
        expires_at=now + timedelta(seconds=300),
        execution_payload=payload,
    )
    assert plan.tier == "GREEN"

    with pytest.raises(ValidationError, match="TTL"):
        AdjudicationPlan(
            plan_id="plan-bad",
            claim_id="CLM-1",
            action_type="APPROVE_STANDARD_PAYOUT",
            risk_score=1,
            tier="GREEN",
            tier_color=TIER_COLORS["GREEN"],
            issued_at=now,
            expires_at=now + timedelta(seconds=301),
            execution_payload=payload,
        )

    with pytest.raises(ValidationError, match="timezone-aware"):
        AdjudicationPlan(
            plan_id="plan-naive",
            claim_id="CLM-1",
            action_type="APPROVE_STANDARD_PAYOUT",
            risk_score=1,
            tier="GREEN",
            tier_color=TIER_COLORS["GREEN"],
            issued_at=now.replace(tzinfo=None),
            expires_at=now + timedelta(seconds=60),
            execution_payload=payload,
        )

    event = AuditEvent(
        event_id="evt-1",
        plan_id="plan-1",
        claim_id="CLM-1",
        action_type="APPROVE_STANDARD_PAYOUT",
        tier="GREEN",
        risk_score=1,
        quarantined=False,
        engine_used="tertiary",
        plan_digest="abc",
        timestamp_utc=now,
    )
    assert event.timestamp_utc.tzinfo is not None

    with pytest.raises(ValidationError, match="timezone-aware"):
        AuditEvent(
            event_id="evt-2",
            plan_id="plan-1",
            claim_id="CLM-1",
            action_type="APPROVE_STANDARD_PAYOUT",
            tier="GREEN",
            risk_score=1,
            quarantined=False,
            engine_used="tertiary",
            plan_digest="abc",
            timestamp_utc=now.replace(tzinfo=None),
        )


def test_package_shims_and_action_enum() -> None:
    """Verify top-level compatibility shims and canonical ActionType set."""
    assert len(VALID_ACTION_TYPES) == 6
    assert hasattr(pkg, "GuardrailEngine")
    assert hasattr(pkg, "HeuristicsEngine")
    assert hasattr(pkg, "AuditLedgerStore")
    decision = AdjudicationDecision(
        claim_id="CLM-1",
        action_type="APPROVE_STANDARD_PAYOUT",
        risk_score=1,
        tier="GREEN",
        rationale="Valid claim.",
        citation_confidence=0.95,
    )
    assert decision.quarantined is False
