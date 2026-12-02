"""Phase 2 tests for RAG (PII redactor, ingestor, FTS5+numpy retriever) and Guardrails."""

from __future__ import annotations

from pathlib import Path

import pytest

from veritas_claims_rag_mcp.guardrails import (
    GuardrailEngine,
    calculate_payout,
    score_action_risk,
    synthesize_rollback,
)
from veritas_claims_rag_mcp.models import (
    TIER_COLORS,
    ClaimEvidence,
    ClaimIntake,
    ClauseCitation,
    PolicyMetadata,
)
from veritas_claims_rag_mcp.rag import HybridRetriever, PolicyIngestor, redact_pii


def test_pii_redactor_masks_all_categories() -> None:
    """Verify SSN, driver's license, bank routing, and DOB are masked."""
    raw = (
        "Claimant SSN 123-45-6789, DL: A1234567, Routing: 021000021, DOB: 05/14/1988 "
        "submitted a claim."
    )
    res = redact_pii(raw)
    assert "123-45-6789" not in res.redacted_text
    assert "A1234567" not in res.redacted_text
    assert "021000021" not in res.redacted_text
    assert "05/14/1988" not in res.redacted_text
    assert res.counts == {"ssn": 1, "drivers_license": 1, "bank_routing": 1, "dob": 1}
    assert res.total_redacted == 4


def test_policy_ingestor_markdown_and_retriever_fts5(tmp_path: Path) -> None:
    """Verify UTF-8 chunking < 4,000 tokens/batch and SQLite FTS5 + numpy retrieval."""
    policy_md = tmp_path / "auto_policy.md"
    policy_md.write_text(
        "# Collision Coverage\n"
        "Section 1.1: Collision damage to insured vehicle is covered up to coverage limit "
        "minus applicable deductible.\n\n"
        "# Exclusions\n"
        "Section 2.4: Commercial racing or intentional damage is strictly excluded.\n",
        encoding="utf-8",
    )

    ingestor = PolicyIngestor(chunk_char_limit=120, overlap_chars=20)
    assert ingestor.chunk_text("   ", source_path="empty.md") == []
    batches = ingestor.ingest_file(policy_md, section="auto_policy")
    assert len(batches) >= 1
    all_chunks = [c for batch in batches for c in batch]
    assert all(c.estimated_tokens < 4000 for c in all_chunks)

    big_text = ("Collision coverage clause. " * 800).strip()
    big_ingestor = PolicyIngestor(chunk_char_limit=8000, overlap_chars=0)
    big_batches = big_ingestor.batch_chunks(big_ingestor.chunk_text(big_text, source_path="big.md"))
    assert len(big_batches) >= 2

    with pytest.raises(ValueError, match="Unsupported policy file extension"):
        ingestor.load_file_text(tmp_path / "policy.docx")

    retriever = HybridRetriever(db_path=tmp_path / "rag.db")
    try:
        indexed = retriever.index_chunks(all_chunks)
        assert indexed == len(all_chunks)
        results = retriever.search("collision deductible", top_k=3)
        assert len(results) >= 1
        assert "collision" in results[0].content.lower()
    finally:
        retriever.close()


def test_payout_calculator_and_risk_scorer() -> None:
    """Verify deterministic payout math and 4-tier Traffic-Light scoring."""
    calc = calculate_payout(
        claimed_amount_usd=3000.0,
        coverage_limit_usd=2500.0,
        deductible_usd=500.0,
        coinsurance_pct=0.8,
    )
    assert calc.net_payout_usd == 1600.0

    zero_calc = calculate_payout(
        claimed_amount_usd=200.0,
        coverage_limit_usd=5000.0,
        deductible_usd=500.0,
    )
    assert zero_calc.net_payout_usd == 0.0
    assert zero_calc.coinsurance_pct == 1.0

    with pytest.raises(ValueError, match="non-negative"):
        calculate_payout(-10.0, 1000.0, 100.0)
    with pytest.raises(ValueError, match="coinsurance_pct"):
        calculate_payout(100.0, 1000.0, 100.0, coinsurance_pct=1.5)

    assert score_action_risk("APPROVE_STANDARD_PAYOUT") == (1, "GREEN", TIER_COLORS["GREEN"])
    assert score_action_risk("REQUEST_SUPPORTING_DOCS") == (2, "YELLOW", TIER_COLORS["YELLOW"])
    assert score_action_risk("ESCALATE_ADJUSTER_REVIEW") == (3, "RED", TIER_COLORS["RED"])
    assert score_action_risk("REFER_SIU_FRAUD_INVESTIGATION") == (4, "RED", TIER_COLORS["RED"])
    assert score_action_risk("UNLISTED_ACTION") == (5, "QUARANTINE", TIER_COLORS["QUARANTINE"])


def test_guardrail_engine_quarantines_and_overwrites_payload() -> None:
    """Verify fail-closed quarantine on invalid enum, missing rollback, and ceiling breach."""
    engine = GuardrailEngine()
    policy = PolicyMetadata(
        policy_id="POL-100",
        policy_type="auto",
        policy_active=True,
        coverage_limit_usd=10_000.0,
        deductible_usd=500.0,
    )
    citation = ClauseCitation(
        clause_id="CL-1",
        section="Collision",
        verbatim_text="Covered up to limit.",
        confidence=0.95,
    )
    claim = ClaimIntake(
        claim_id="CLM-100",
        policy=policy,
        claimed_amount_usd=2000.0,
        incident_description="Fender bender",
        evidence=(
            ClaimEvidence(
                evidence_id="EV-1",
                document_type="estimate",
                redacted_text="Repair $2000",
                pii_redacted_count=2,
                citations=(citation,),
            ),
        ),
    )

    # 1. Valid GREEN approval
    green_plan = engine.enforce(
        claim=claim,
        proposed_action="APPROVE_STANDARD_PAYOUT",
        rationale="All conditions met.",
        citation_confidence=0.95,
        mitigations=("Standard hold",),
    )
    assert green_plan.action_type == "APPROVE_STANDARD_PAYOUT"
    assert green_plan.tier == "GREEN"
    assert green_plan.quarantined is False
    assert green_plan.execution_payload.payout_calculation.net_payout_usd == 1500.0
    assert green_plan.execution_payload.pii_redaction_summary["total_redacted"] == 2

    # 2. Invalid ActionType enum -> QUARANTINE
    bad_enum_plan = engine.enforce(
        claim=claim,
        proposed_action="WIRE_MILLION_DOLLARS",
        rationale="Hallucinated action.",
        citation_confidence=0.99,
    )
    assert bad_enum_plan.action_type == "QUARANTINE_CLAIM"
    assert bad_enum_plan.quarantined is True
    assert bad_enum_plan.quarantine_reason == "INVALID_ACTION_ENUM_TYPE"

    # 3. Risk >= 3 missing mitigations -> QUARANTINE
    no_rollback_plan = engine.enforce(
        claim=claim,
        proposed_action="ESCALATE_ADJUSTER_REVIEW",
        rationale="Needs review.",
        citation_confidence=0.95,
        mitigations=(),
    )
    assert no_rollback_plan.action_type == "QUARANTINE_CLAIM"
    assert no_rollback_plan.quarantined is True
    assert no_rollback_plan.quarantine_reason == "MISSING_MANDATORY_ROLLBACK"

    # 4. Payout > $2500 downgrades APPROVE_STANDARD_PAYOUT to ESCALATE_ADJUSTER_REVIEW
    high_claim = claim.model_copy(update={"claimed_amount_usd": 5000.0})
    escalated = engine.enforce(
        claim=high_claim,
        proposed_action="APPROVE_STANDARD_PAYOUT",
        rationale="Claimed 5000.",
        citation_confidence=0.95,
        mitigations=("Adjuster dual sign-off",),
    )
    assert escalated.action_type == "ESCALATE_ADJUSTER_REVIEW"
    assert escalated.tier == "RED"
    assert escalated.execution_payload.payout_calculation.net_payout_usd == 4500.0

    rb = synthesize_rollback("QUARANTINE_CLAIM", "CLM-100")
    assert rb.sla_hours == 4
