"""Phase 7 verification suite: CLI, SSE edge cases, guardrails, and resilience."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import click
import pytest
import uvicorn
from click.testing import CliRunner
from fastapi.testclient import TestClient

from veritas_claims_rag_mcp import cli as cli_module
from veritas_claims_rag_mcp.config import Settings
from veritas_claims_rag_mcp.guardrails.quarantine import GuardrailEngine
from veritas_claims_rag_mcp.mcp.server_sse import (
    _probe_db_health,
    create_app,
    wal_checkpoint_truncate,
)
from veritas_claims_rag_mcp.models.claims import (
    ClaimEvidence,
    ClaimIntake,
    ClauseCitation,
    PolicyMetadata,
)
from veritas_claims_rag_mcp.reasoner.resilience import (
    MemoryWatchdogError,
    check_ram_watchdog,
    get_process_memory_mb,
)


def _sample_claim(
    *,
    claim_id: str = "CLM-2026-7001",
    claimed_amount_usd: float = 1200.0,
    policy_active: bool = True,
    missing_docs: bool = False,
) -> ClaimIntake:
    return ClaimIntake(
        claim_id=claim_id,
        policy=PolicyMetadata(
            policy_id="POL-AUTO-7001",
            policy_type="auto",
            coverage_limit_usd=25000.0,
            deductible_usd=500.0,
            coinsurance_pct=1.0,
            policy_active=policy_active,
        ),
        claimed_amount_usd=claimed_amount_usd,
        incident_description="Rear bumper collision in parking lot.",
        missing_docs=missing_docs,
        evidence=(
            ClaimEvidence(
                evidence_id="EV-7001",
                document_type="police_report",
                redacted_text="Collision occurred at low speed in parking lot.",
                pii_redacted_count=0,
                citations=(
                    ClauseCitation(
                        clause_id="AUTO-COL-4.1",
                        section="Collision Coverage",
                        verbatim_text="Collision coverage applies up to limit minus deductible.",
                        confidence=0.95,
                    ),
                ),
            ),
        ),
    )


def test_cli_adjudicate_live_persists_to_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI adjudicate without --dry-run persists signed plan to SQLite + JSONL."""
    claim_file = tmp_path / "claim.json"
    claim_file.write_text(_sample_claim().model_dump_json(), encoding="utf-8")

    db_path = tmp_path / "ledger.db"
    audit_dir = tmp_path / "audit_logs"
    settings = Settings(
        ENVIRONMENT="development",
        DB_PATH=db_path,
        AUDIT_LOG_DIR=audit_dir,
        PLAN_SIGNING_SECRET="test-phase7-signing-secret",  # pragma: allowlist secret
        # pragma: allowlist secret
        VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET="test-phase7-webhook-secret",
        MCP_API_KEY="test-phase7-api-key",  # pragma: allowlist secret
    )
    monkeypatch.setattr(cli_module, "get_settings", lambda: settings)

    runner = CliRunner()
    result = runner.invoke(cli_module.cli, ["adjudicate", "--claim-file", str(claim_file)])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["claim_id"] == "CLM-2026-7001"
    assert payload["plan_signature"]
    assert db_path.exists()
    assert any(audit_dir.glob("audit-*.jsonl"))


def test_cli_ingest_live_indexes_sqlite_fts5(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI ingest without --dry-run writes chunks to SQLite FTS5 store."""
    policy_file = tmp_path / "auto_policy.md"
    policy_file.write_text(
        "# Auto Policy\n\nCollision coverage pays actual cash value minus deductible.",
        encoding="utf-8",
    )

    db_path = tmp_path / "rag.db"
    settings = Settings(
        ENVIRONMENT="development",
        DB_PATH=db_path,
        AUDIT_LOG_DIR=tmp_path / "audit_logs",
    )
    monkeypatch.setattr(cli_module, "get_settings", lambda: settings)

    runner = CliRunner()
    result = runner.invoke(
        cli_module.cli,
        ["ingest", "--policy-file", str(policy_file), "--section", "auto_collision"],
    )
    assert result.exit_code == 0, result.output
    summary = json.loads(result.output)
    assert summary["dry_run"] is False
    assert summary["chunks"] >= 1
    assert db_path.exists()


def test_cli_run_mcp_stdio_and_sse_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI run-mcp dispatches stdio and sse transports cleanly."""
    settings = Settings(
        ENVIRONMENT="development",
        DB_PATH=tmp_path / "mcp.db",
        AUDIT_LOG_DIR=tmp_path / "audit",
        PORT=8091,
    )
    monkeypatch.setattr(cli_module, "get_settings", lambda: settings)

    called: dict[str, Any] = {}

    def _fake_stdio(*, max_payload_bytes: int) -> int:
        called["stdio"] = max_payload_bytes
        return 0

    def _fake_uvicorn(app: Any, *, host: str, port: int) -> None:
        called["sse"] = (app.title, host, port)

    monkeypatch.setattr(cli_module, "run_stdio_server", _fake_stdio)
    monkeypatch.setattr(uvicorn, "run", _fake_uvicorn)

    runner = CliRunner()
    res_stdio = runner.invoke(cli_module.cli, ["run-mcp", "--transport", "stdio"])
    assert res_stdio.exit_code == 0
    assert called["stdio"] == settings.MAX_PAYLOAD_SIZE_BYTES

    res_sse = runner.invoke(cli_module.cli, ["run-mcp", "--transport", "sse", "--port", "8099"])
    assert res_sse.exit_code == 0
    assert called["sse"] == ("Veritas Claims RAG & MCP Server", "127.0.0.1", 8099)


def test_cli_main_entrypoint_and_exit_handling(monkeypatch: pytest.MonkeyPatch) -> None:
    """CLI main() prints help, handles --version, and propagates click.exceptions.Exit."""
    assert cli_module.main([]) == 0

    with pytest.raises(SystemExit) as version_exc:
        cli_module.main(["--version"])
    assert version_exc.value.code == 0

    def _raise_exit(*_args: Any, **_kwargs: Any) -> None:
        raise click.exceptions.Exit(2)

    monkeypatch.setattr(cli_module.cli, "main", _raise_exit)
    with pytest.raises(SystemExit) as exit_exc:
        cli_module.main(["adjudicate"])
    assert exit_exc.value.code == 2


def test_sse_edge_cases_auth_bypass_invalid_headers_and_utf8(tmp_path: Path) -> None:
    """Verify non-prod REQUIRE_AUTH=False, invalid Content-Length, invalid UTF-8, and 202."""
    db_path = tmp_path / "sse_health.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE IF NOT EXISTS ping (id INTEGER PRIMARY KEY);")
    conn.commit()
    conn.close()

    settings = Settings(
        ENVIRONMENT="development",
        REQUIRE_AUTH=False,
        DB_PATH=db_path,
        AUDIT_LOG_DIR=tmp_path / "audit",
    )
    app = create_app(settings)

    assert wal_checkpoint_truncate(":memory:") is False
    assert wal_checkpoint_truncate(tmp_path / "does_not_exist.db") is False
    assert _probe_db_health(":memory:") == "ok"
    assert _probe_db_health(db_path) == "ok"

    with TestClient(app) as client:
        health_resp = client.get("/v1/health")
        assert health_resp.status_code == 200
        assert health_resp.json()["db_status"] == "ok"

        # Invalid Content-Length header -> HTTP 400
        bad_len_resp = client.post(
            "/v1/messages",
            content=b"{}",
            headers={"Content-Length": "not-an-int"},
        )
        assert bad_len_resp.status_code == 400

        # Invalid UTF-8 bytes -> JSON-RPC -32700
        bad_utf8_resp = client.post(
            "/v1/messages",
            content=b"\xff\xfe\xfd",
            headers={"Content-Type": "application/json"},
        )
        assert bad_utf8_resp.status_code == 200
        assert bad_utf8_resp.json()["error"]["code"] == -32700

        # Notification (no id) -> HTTP 202 Accepted
        notif_resp = client.post(
            "/v1/messages",
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        assert notif_resp.status_code == 202
        assert notif_resp.json() == {"status": "accepted"}

        # Keepalive SSE stream terminates cleanly when shutdown_event is set
        app.state.shutdown_event.set()
        sse_resp = client.get("/v1/sse?keepalive=true")
        assert sse_resp.status_code == 200
        assert "event: endpoint" in sse_resp.text


def test_guardrail_engine_downgrade_and_explicit_quarantine() -> None:
    """Verify APPROVE_STANDARD_PAYOUT downgrade without mitigations and explicit quarantine."""
    engine = GuardrailEngine()
    high_claim = _sample_claim(claimed_amount_usd=10000.0)
    downgraded = engine.enforce(
        claim=high_claim,
        proposed_action="APPROVE_STANDARD_PAYOUT",
        rationale="Claim exceeds auto-approval ceiling without mitigations.",
        citation_confidence=0.95,
        mitigations=(),
    )
    assert downgraded.quarantined is True
    assert downgraded.quarantine_reason == "MISSING_MANDATORY_ROLLBACK"
    assert downgraded.action_type == "QUARANTINE_CLAIM"

    explicit = engine.enforce(
        claim=_sample_claim(claimed_amount_usd=1000.0),
        proposed_action="QUARANTINE_CLAIM",
        rationale="Manual quarantine requested.",
        citation_confidence=0.95,
        mitigations=("Hold payout pending SIU review",),
    )
    assert explicit.quarantined is True
    assert explicit.quarantine_reason == "EXPLICIT_QUARANTINE"

    blank_claim = _sample_claim().model_copy(update={"claim_id": "   "})
    with pytest.raises(ValueError, match="claim_id must not be blank"):
        engine.enforce(
            claim=blank_claim,
            proposed_action="APPROVE_STANDARD_PAYOUT",
            rationale="Blank claim id.",
            citation_confidence=0.95,
        )


def test_resilience_ram_watchdog_and_proc_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify RAM watchdog breach and /proc/self/status fallback parsing."""
    with pytest.raises(MemoryWatchdogError, match="RAM watchdog triggered"):
        check_ram_watchdog(threshold_mb=1750.0, memory_mb_provider=lambda: 1800.0)

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(Path, "exists", lambda _self: True)
    monkeypatch.setattr(
        Path,
        "read_text",
        lambda _self, encoding="utf-8": "Name:\tpython\nVmRSS:\t  102400 kB\n",
    )
    assert get_process_memory_mb() == 100.0
