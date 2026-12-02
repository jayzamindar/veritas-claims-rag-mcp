"""Phase 12 adversarial red-team regression tests (ADV-001 through ADV-005)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from veritas_claims_rag_mcp.config import Settings
from veritas_claims_rag_mcp.guardrails.payout_calculator import calculate_payout
from veritas_claims_rag_mcp.heuristics.exclusion_rules import evaluate_exclusion_ambiguity
from veritas_claims_rag_mcp.ledger.store import AuditLedgerStore
from veritas_claims_rag_mcp.mcp.server_sse import create_app, wal_checkpoint_truncate
from veritas_claims_rag_mcp.models.claims import ClaimIntake, PolicyMetadata
from veritas_claims_rag_mcp.reasoner.prompt_compiler import clean_gemini_schema


def test_adv001_rejects_non_finite_monetary_values() -> None:
    """ADV-001: Reject Inf/NaN monetary inputs in Pydantic contracts and calculate_payout."""
    with pytest.raises(ValidationError):
        PolicyMetadata(
            policy_id="POL-INF-1",
            policy_type="auto",
            policy_active=True,
            coverage_limit_usd=float("inf"),
            deductible_usd=500.0,
        )

    with pytest.raises(ValidationError):
        ClaimIntake(
            claim_id="CLM-INF-1",
            policy=PolicyMetadata(
                policy_id="POL-OK-1",
                policy_type="auto",
                policy_active=True,
                coverage_limit_usd=10000.0,
                deductible_usd=500.0,
            ),
            claimed_amount_usd=float("inf"),
            incident_description="Valid description",
        )

    with pytest.raises(ValueError, match="finite"):
        calculate_payout(
            claimed_amount_usd=float("inf"),
            coverage_limit_usd=10000.0,
            deductible_usd=500.0,
        )


def test_adv002_punctuation_and_hyphen_cannot_bypass_exclusion_ambiguity() -> None:
    """ADV-002: Punctuation/hyphens in incident narrative still trigger partial exclusion check."""
    claim = ClaimIntake(
        claim_id="CLM-PUNCT-1",
        policy=PolicyMetadata(
            policy_id="POL-HOME-1",
            policy_type="homeowners",
            policy_active=True,
            coverage_limit_usd=50000.0,
            deductible_usd=1000.0,
            exclusions=("gradual wear and tear",),
        ),
        claimed_amount_usd=2000.0,
        incident_description="Cabinet damage from gradual-wear, and rust.",
    )
    ambiguity = evaluate_exclusion_ambiguity(claim, citation_confidence=0.95)
    assert ambiguity is not None
    assert "gradual wear and tear" in ambiguity


def test_adv003_clean_gemini_schema_preserves_ref_description_and_breaks_cycles() -> None:
    """ADV-003: clean_gemini_schema handles cyclic $ref and preserves outer description."""
    schema = {
        "$defs": {
            "Node": {
                "type": "object",
                "properties": {
                    "label": {"type": "string"},
                    "next": {"$ref": "#/$defs/Node", "description": "Recursive link"},
                },
            }
        },
        "type": "object",
        "properties": {
            "root": {"$ref": "#/$defs/Node", "description": "Root node"},
        },
    }
    cleaned = clean_gemini_schema(schema)
    root_prop = cleaned["properties"]["root"]
    assert root_prop["description"] == "Root node"
    assert root_prop["properties"]["next"] == {"type": "object"}


def test_adv004_wal_checkpoint_truncate_acquires_filelock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADV-004: Shutdown wal_checkpoint_truncate coordinates via .lock file."""
    from filelock import FileLock

    db_path = tmp_path / "ledger.db"
    store = AuditLedgerStore(
        db_path=db_path,
        audit_log_dir=tmp_path / "audit_logs",
        signing_secret="test-signing-secret-1234",
    )
    assert store.get_schema_version() == 2

    acquired: list[str] = []

    class TrackingFileLock(FileLock):
        def __enter__(self) -> TrackingFileLock:
            acquired.append(str(self.lock_file))
            return super().__enter__()

    monkeypatch.setattr("veritas_claims_rag_mcp.mcp.server_sse.FileLock", TrackingFileLock)
    assert wal_checkpoint_truncate(db_path) is True
    assert acquired == [f"{db_path}.lock"]


def test_adv005_negative_content_length_rejected_with_400(tmp_path: Path) -> None:
    """ADV-005: Negative Content-Length header is rejected with HTTP 400."""
    settings = Settings(
        ENVIRONMENT="development",
        REQUIRE_AUTH=False,
        DB_PATH=tmp_path / "sse.db",
        AUDIT_LOG_DIR=tmp_path / "audit_logs",
        PLAN_SIGNING_SECRET="test-signing-secret-1234",
        VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET="test-webhook-secret-1234",
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        resp = client.post(
            "/v1/messages",
            headers={"Content-Length": "-5", "Content-Type": "application/json"},
            content=b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}',
        )
    assert resp.status_code == 400
    assert "Invalid Content-Length" in resp.json()["detail"]
