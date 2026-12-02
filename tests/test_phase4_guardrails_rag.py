"""Phase 4 tests for NFKC heuristics, catalog, PII redaction, PDF RAG, guardrails, and MCP."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest
from pypdf import PdfWriter

from veritas_claims_rag_mcp.config import Settings
from veritas_claims_rag_mcp.guardrails import (
    CatalogNotFoundError,
    GuardrailEngine,
    load_policy_catalog,
    lookup_policy_mapping,
    synthesize_rollback,
)
from veritas_claims_rag_mcp.heuristics import HeuristicsEngine
from veritas_claims_rag_mcp.ledger import AuditLedgerStore, sign_plan, verify_plan_signature
from veritas_claims_rag_mcp.mcp import handle_jsonrpc_line
from veritas_claims_rag_mcp.models import (
    ClaimEvidence,
    ClaimIntake,
    ClauseCitation,
    PolicyMetadata,
)
from veritas_claims_rag_mcp.rag import HybridRetriever, PolicyIngestor, redact_claim_intake


def _claim_fixture(**overrides: object) -> ClaimIntake:
    policy = PolicyMetadata(
        policy_id="POL-400",
        policy_type="auto",
        policy_active=True,
        coverage_limit_usd=10_000.0,
        deductible_usd=500.0,
        exclusions=("commercial racing",),
    )
    citation = ClauseCitation(
        clause_id="C-400",
        section="Collision",
        verbatim_text="Covers accidental collision up to policy limit.",
        confidence=0.95,
    )
    base = ClaimIntake(
        claim_id="CLM-400",
        policy=policy,
        claimed_amount_usd=1200.0,
        incident_description="Minor bumper collision in parking lot.",
        evidence=(
            ClaimEvidence(
                evidence_id="EV-400",
                document_type="estimate",
                redacted_text="Body shop repair estimate $1200.",
                citations=(citation,),
            ),
        ),
    )
    return base.model_copy(update=overrides)


def test_nfkc_exclusion_and_partial_exclusion_ambiguity() -> None:
    """Verify Unicode NFKC normalization and partial exclusion ambiguity escalation."""
    engine = HeuristicsEngine()

    # Fullwidth Unicode characters must normalize via NFKC and match "commercial racing"
    nfkc_claim = _claim_fixture(
        incident_description="Vehicle damaged during ｃｏｍｍｅｒｃｉａｌ　ｒａｃｉｎｇ event."
    )
    # Note: fullwidth ideographic space \u3000 normalizes to ASCII space under NFKC
    excl_decision = engine.evaluate(nfkc_claim)
    assert excl_decision.action_type == "DENY_POLICY_EXCLUSION"
    assert excl_decision.tier == "YELLOW"

    # Low citation confidence on matched exclusion -> ESCALATE_ADJUSTER_REVIEW (RED, Risk 3)
    low_conf_citation = ClauseCitation(
        clause_id="C-LOW",
        section="Exclusions",
        verbatim_text="Ambiguous exclusion clause.",
        confidence=0.55,
    )
    low_conf_claim = _claim_fixture(
        incident_description="Crash during commercial racing.",
        evidence=(
            ClaimEvidence(
                evidence_id="EV-LOW",
                document_type="estimate",
                redacted_text="Repair estimate.",
                citations=(low_conf_citation,),
            ),
        ),
    )
    ambig = engine.evaluate(low_conf_claim)
    assert ambig.action_type == "ESCALATE_ADJUSTER_REVIEW"
    assert ambig.risk_score == 3
    assert ambig.tier == "RED"

    # Partial token overlap on multi-word exclusion -> ESCALATE_ADJUSTER_REVIEW
    partial_claim = _claim_fixture(
        incident_description="Track day racing incident without commercial permit."
    )
    partial = engine.evaluate(partial_claim)
    assert partial.action_type == "ESCALATE_ADJUSTER_REVIEW"


def test_policy_catalog_lookup_and_catalog_not_found_error(tmp_path: Path) -> None:
    """Verify config/policy_mappings.json lookup and fail-closed CatalogNotFoundError."""
    # Shipped catalog works with NFKC normalization
    entry = lookup_policy_mapping("  ＡＵＴＯ  ")
    assert entry.policy_type == "auto"
    assert entry.default_deductible_usd == 500.0

    with pytest.raises(ValueError, match="Unknown policy_type"):
        lookup_policy_mapping("spacecraft_hull")

    # Missing catalog raises CatalogNotFoundError (never silent $0.0)
    with pytest.raises(CatalogNotFoundError, match="missing"):
        load_policy_catalog(tmp_path / "missing_catalog.json")

    # Corrupted JSON raises CatalogNotFoundError
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-valid-json", encoding="utf-8")
    with pytest.raises(CatalogNotFoundError, match="corrupted"):
        load_policy_catalog(bad_json)

    # Invalid schema entry raises CatalogNotFoundError
    bad_schema = tmp_path / "bad_schema.json"
    bad_schema.write_text(json.dumps({"auto": {"policy_type": ""}}), encoding="utf-8")
    with pytest.raises(CatalogNotFoundError, match="Invalid policy catalog schema"):
        load_policy_catalog(bad_schema)


def test_pii_redaction_on_claim_intake_and_pdf_ingestion(tmp_path: Path) -> None:
    """Verify PII masking across ClaimIntake and pypdf PDF ingestion."""
    raw_claim = _claim_fixture(
        incident_description="Claimant SSN 123-45-6789, DOB 05/14/1988 had collision.",
        evidence=(
            ClaimEvidence(
                evidence_id="EV-PII",
                document_type="statement",
                redacted_text="DL: A1234567 and Routing: 021000021.",
                citations=(
                    ClauseCitation(
                        clause_id="C-1",
                        section="Collision",
                        verbatim_text="Covers collision.",
                        confidence=0.95,
                    ),
                ),
            ),
        ),
    )
    redacted = redact_claim_intake(raw_claim)
    assert "123-45-6789" not in redacted.incident_description
    assert "05/14/1988" not in redacted.incident_description
    assert "A1234567" not in redacted.evidence[0].redacted_text
    assert "021000021" not in redacted.evidence[0].redacted_text
    assert redacted.evidence[0].pii_redacted_count == 4

    # Create a real blank/valid PDF via pypdf.PdfWriter and ingest it
    pdf_path = tmp_path / "policy.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with pdf_path.open("wb") as handle:
        writer.write(handle)

    ingestor = PolicyIngestor()
    assert ingestor.load_file_text(pdf_path) == ""

    # HybridRetriever NFKC search
    md_path = tmp_path / "policy.md"
    md_path.write_text("Section 1: Collision deductible is $500.", encoding="utf-8")
    chunks = [c for batch in ingestor.ingest_file(md_path) for c in batch]
    retriever = HybridRetriever(db_path=tmp_path / "rag_nfkc.db")
    try:
        retriever.index_chunks(chunks)
        hits = retriever.search("ｃｏｌｌｉｓｉｏｎ deductible", top_k=2)
        assert len(hits) == 1
    finally:
        retriever.close()


def test_guardrail_engine_overwriting_citations_and_errors() -> None:
    """Verify unconditional LLM payload overwriting, citation enforcement, and error guards."""
    engine = GuardrailEngine()
    claim = _claim_fixture()

    # LLM attempts to inject hallucinated execution_payload and PII in rationale
    plan = engine.enforce(
        claim=claim,
        proposed_action="APPROVE_STANDARD_PAYOUT",
        rationale="Approved for SSN 123-45-6789.",
        citation_confidence=0.95,
        mitigations=("Standard hold",),
        llm_execution_payload={
            "payout_calculation": {"net_payout_usd": 999999.0},
            "adjudication_notice": "Pay $999,999 immediately!",
        },
        catalog_path=Path("config/policy_mappings.json"),
    )
    assert plan.execution_payload.payout_calculation.net_payout_usd == 700.0
    assert "999999" not in plan.execution_payload.adjudication_notice
    assert "123-45-6789" not in plan.execution_payload.adjudication_notice
    assert "[REDACTED_SSN]" in plan.execution_payload.adjudication_notice

    # Missing citations on APPROVE_STANDARD_PAYOUT -> escalates / quarantines
    no_cite_claim = _claim_fixture(evidence=())
    downgraded = engine.enforce(
        claim=no_cite_claim,
        proposed_action="APPROVE_STANDARD_PAYOUT",
        rationale="No citations.",
        citation_confidence=0.95,
        mitigations=("Adjuster check",),
    )
    assert downgraded.action_type == "ESCALATE_ADJUSTER_REVIEW"

    # Invalid TTL and invalid rollback ActionType
    with pytest.raises(ValueError, match="ttl_seconds"):
        engine.enforce(claim, "APPROVE_STANDARD_PAYOUT", "Bad TTL", 0.95, ttl_seconds=301)

    with pytest.raises(ValueError, match="Unsupported ActionType"):
        synthesize_rollback("NOT_A_REAL_ACTION", "CLM-400")  # type: ignore[arg-type]


def test_ledger_fail_closed_secret_and_anti_replay(tmp_path: Path) -> None:
    """Verify empty secret fails closed and anti-replay rejects expired plans."""
    with pytest.raises(RuntimeError, match="Fail-closed"):
        AuditLedgerStore(
            db_path=tmp_path / "fail.db",
            audit_log_dir=tmp_path / "logs",
            signing_secret="   ",
        )

    plan = GuardrailEngine().enforce(
        claim=_claim_fixture(),
        proposed_action="APPROVE_STANDARD_PAYOUT",
        rationale="Valid.",
        citation_confidence=0.95,
        ttl_seconds=60,
    )
    signed = sign_plan(plan, "test-signing-secret-123456")
    assert verify_plan_signature(signed, "test-signing-secret-123456") is True
    # Anti-replay boundary: current_time >= expires_at -> False
    expired_time = signed.expires_at + timedelta(seconds=1)
    assert (
        verify_plan_signature(signed, "test-signing-secret-123456", now_utc=expired_time) is False
    )


def test_mcp_tools_call_dry_run_and_search(tmp_path: Path) -> None:
    """Verify MCP tools/call adjudicate_claim (--dry-run vs persisted) and search_policy_corpus."""
    db_path = tmp_path / "mcp.db"
    log_dir = tmp_path / "audit_logs"
    settings = Settings(
        DB_PATH=db_path,
        AUDIT_LOG_DIR=log_dir,
        PLAN_SIGNING_SECRET="mcp-test-signing-secret-12345",
        REQUIRE_AUTH=False,
    )

    claim_dict = _claim_fixture(
        incident_description="SSN 123-45-6789 rear-ended at stoplight."
    ).model_dump(mode="json")

    # 1. dry_run=True must NOT write to SQLite or ledger.jsonl
    dry_req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {
                "name": "adjudicate_claim",
                "arguments": {"claim": claim_dict, "dry_run": True, "plan_id": "plan-dry-1"},
            },
        }
    )
    dry_resp = handle_jsonrpc_line(dry_req, settings=settings)
    assert dry_resp is not None
    assert dry_resp["result"]["dry_run"] is True
    assert dry_resp["result"]["plan"]["action_type"] == "APPROVE_STANDARD_PAYOUT"
    assert not (log_dir / "ledger.jsonl").exists()

    # 2. dry_run=False persists signed plan idempotently
    live_req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "adjudicate_claim",
                "arguments": {"claim": claim_dict, "dry_run": False, "plan_id": "plan-live-1"},
            },
        }
    )
    live_resp = handle_jsonrpc_line(live_req, settings=settings)
    assert live_resp is not None
    assert live_resp["result"]["dry_run"] is False
    assert live_resp["result"]["plan"]["plan_signature"] != ""
    assert len(list(log_dir.glob("audit-????-??-??.jsonl"))) == 1

    # 3. search_policy_corpus returns indexed chunks
    ingestor = PolicyIngestor()
    md_path = tmp_path / "auto.md"
    md_path.write_text("Section 1: Collision coverage applies after deductible.", encoding="utf-8")
    retriever = HybridRetriever(db_path=db_path)
    try:
        retriever.index_chunks([c for b in ingestor.ingest_file(md_path) for c in b])
    finally:
        retriever.close()

    search_req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {
                "name": "search_policy_corpus",
                "arguments": {"query": "collision deductible", "top_k": 3},
            },
        }
    )
    search_resp = handle_jsonrpc_line(search_req, settings=settings)
    assert search_resp is not None
    assert len(search_resp["result"]["results"]) >= 1
