"""Phase 5 tests for dual-transport MCP (stdio + SSE), auth, 10MB guard, and catalog."""

from __future__ import annotations

import io
import json
import logging
import sqlite3
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient

from veritas_claims_rag_mcp.config import Settings
from veritas_claims_rag_mcp.mcp.server_sse import (
    SensitiveQueryParamFilter,
    create_app,
    wal_checkpoint_truncate,
)
from veritas_claims_rag_mcp.mcp.server_stdio import (
    MCP_PROTOCOL_VERSION,
    handle_jsonrpc_line,
    run_stdio_server,
)


class _ChunkedBinaryReader:
    """Simulate a binary stream that splits multibyte UTF-8 sequences across read() calls."""

    def __init__(self, chunks: list[bytes], raise_eof_at_end: bool = False) -> None:
        self._chunks = list(chunks)
        self._raise_eof = raise_eof_at_end

    def read(self, _size: int = -1) -> bytes:
        if not self._chunks:
            if self._raise_eof:
                raise EOFError("simulated EOF")
            return b""
        return self._chunks.pop(0)


class _BrokenPipeWriter:
    """Simulate a closed stdout pipe raising BrokenPipeError on write."""

    def write(self, _data: bytes) -> int:
        raise BrokenPipeError("broken pipe")

    def flush(self) -> None:
        pass


def _sample_claim_payload(claim_id: str = "CLM-MCP-1001") -> dict[str, Any]:
    return {
        "claim_id": claim_id,
        "policy": {
            "policy_id": "POL-AUTO-1001",
            "policy_type": "auto",
            "policy_active": True,
            "coverage_limit_usd": 25000.0,
            "deductible_usd": 250.0,
            "coinsurance_pct": 1.0,
            "days_since_policy_inception": 365,
        },
        "claimed_amount_usd": 1200.0,
        "incident_description": "Rear-end collision at stoplight with bumper damage.",
        "missing_docs": False,
        "evidence": [
            {
                "evidence_id": "EV-1",
                "document_type": "police_report",
                "redacted_text": "Rear-end collision verified.",
                "citations": [
                    {
                        "clause_id": "AUTO-COLL-01",
                        "section": "coverage",
                        "verbatim_text": "Covers collision bumper repair.",
                        "confidence": 0.95,
                    }
                ],
            }
        ],
    }


def test_stdio_utf8_multibyte_boundary_and_broken_pipe_eof(tmp_path: Path) -> None:
    """Ensure stdio accumulates raw bytes to newline boundaries and handles BrokenPipe/EOF."""
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": MCP_PROTOCOL_VERSION, "note": "Veritas — 🚀 café"},
    }
    raw_bytes = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
    # Split right inside the 4-byte emoji / multibyte UTF-8 sequence.
    split_idx = raw_bytes.index("🚀".encode()) + 2
    reader = _ChunkedBinaryReader([raw_bytes[:split_idx], raw_bytes[split_idx:]])
    out_buf = io.BytesIO()

    exit_code = run_stdio_server(
        stdin=reader,  # type: ignore[arg-type]
        stdout=out_buf,
        settings=Settings(DB_PATH=tmp_path / "stdio.db", AUDIT_LOG_DIR=tmp_path / "audit"),
    )
    assert exit_code == 0
    response = json.loads(out_buf.getvalue().decode("utf-8").strip())
    assert response["result"]["protocolVersion"] == "2024-11-05"
    assert set(response["result"]["capabilities"]) == {"tools", "prompts", "resources"}

    # EOFError on stdin exits cleanly with 0.
    eof_reader = _ChunkedBinaryReader([], raise_eof_at_end=True)
    assert run_stdio_server(stdin=eof_reader, stdout=io.BytesIO()) == 0  # type: ignore[arg-type]

    # BrokenPipeError on stdout exits cleanly with 0.
    pipe_reader = _ChunkedBinaryReader([raw_bytes])
    assert (
        run_stdio_server(
            stdin=pipe_reader,  # type: ignore[arg-type]
            stdout=_BrokenPipeWriter(),  # type: ignore[arg-type]
        )
        == 0
    )


def test_stdio_oversized_frame_invalid_utf8_and_notifications() -> None:
    """Verify 10MB raw-byte cap, invalid UTF-8 handling, and notification silence."""
    oversized_bytes = (json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n").encode(
        "utf-8"
    )
    out_buf = io.BytesIO()
    run_stdio_server(
        stdin=_ChunkedBinaryReader([oversized_bytes]),  # type: ignore[arg-type]
        stdout=out_buf,
        max_payload_bytes=16,
    )
    err_resp = json.loads(out_buf.getvalue().decode("utf-8").strip())
    assert err_resp["error"]["code"] == -32600

    bad_utf8 = handle_jsonrpc_line(b"\xff\xfe\xfd\n")
    assert bad_utf8 is not None and bad_utf8["error"]["code"] == -32700

    notif = handle_jsonrpc_line(
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
    )
    assert notif is None

    bad_ver = handle_jsonrpc_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"},
            }
        )
    )
    assert bad_ver is not None and bad_ver["error"]["code"] == -32602


def test_mcp_tools_prompts_and_resources_end_to_end(tmp_path: Path) -> None:
    """Verify full tools/*, prompts/*, and resources/* catalog under veritas://."""
    settings = Settings(
        DB_PATH=tmp_path / "mcp_e2e.db",
        AUDIT_LOG_DIR=tmp_path / "audit",
        PLAN_SIGNING_SECRET="mcp-test-signing-secret-12345",
    )

    # 1. Tools catalog
    tools_list = handle_jsonrpc_line(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
        settings=settings,
    )
    assert tools_list is not None
    tool_names = {t["name"] for t in tools_list["result"]["tools"]}
    assert tool_names == {
        "ingest_policy_document",
        "adjudicate_claim",
        "get_claims_audit_summary",
        "search_policy_corpus",
    }

    ingest_resp = handle_jsonrpc_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "ingest_policy_document",
                    "arguments": {
                        "content": "Auto collision coverage includes rear-end bumper repair.",
                        "source_path": "auto_policy.md",
                        "section": "coverage",
                    },
                },
            }
        ),
        settings=settings,
    )
    assert ingest_resp is not None
    assert ingest_resp["result"]["chunks_indexed"] >= 1

    search_resp = handle_jsonrpc_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "search_policy_corpus",
                    "arguments": {"query": "bumper repair", "top_k": 3},
                },
            }
        ),
        settings=settings,
    )
    assert search_resp is not None
    assert len(search_resp["result"]["results"]) >= 1

    adj_resp = handle_jsonrpc_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "adjudicate_claim",
                    "arguments": {
                        "claim": _sample_claim_payload("CLM-MCP-1001"),
                        "dry_run": False,
                        "plan_id": "plan-mcp-1001",
                    },
                },
            }
        ),
        settings=settings,
    )
    assert adj_resp is not None
    assert adj_resp["result"]["dry_run"] is False
    assert adj_resp["result"]["plan"]["action_type"] == "APPROVE_STANDARD_PAYOUT"

    summary_resp = handle_jsonrpc_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "get_claims_audit_summary", "arguments": {"limit": 100}},
            }
        ),
        settings=settings,
    )
    assert summary_resp is not None
    assert summary_resp["result"]["total_events"] >= 1
    assert summary_resp["result"]["total_net_payout_usd"] == 950.0

    # 2. Prompts catalog
    prompts_list = handle_jsonrpc_line(
        json.dumps({"jsonrpc": "2.0", "id": 6, "method": "prompts/list"}),
        settings=settings,
    )
    assert prompts_list is not None
    prompt_names = {p["name"] for p in prompts_list["result"]["prompts"]}
    assert prompt_names == {
        "veritas_claims_adjudication_runbook",
        "adjudication_rollback_procedure",
    }

    prompt_runbook = handle_jsonrpc_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "prompts/get",
                "params": {
                    "name": "veritas_claims_adjudication_runbook",
                    "arguments": {"claim_id": "CLM-MCP-1001", "policy_type": "auto"},
                },
            }
        ),
        settings=settings,
    )
    assert prompt_runbook is not None
    assert "CLM-MCP-1001" in prompt_runbook["result"]["messages"][0]["content"]["text"]

    prompt_rollback = handle_jsonrpc_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "prompts/get",
                "params": {
                    "name": "adjudication_rollback_procedure",
                    "arguments": {"plan_id": "plan-mcp-1001", "reason": "Audit review"},
                },
            }
        ),
        settings=settings,
    )
    assert prompt_rollback is not None
    assert "plan-mcp-1001" in prompt_rollback["result"]["messages"][0]["content"]["text"]

    # 3. Resources catalog & reads
    res_templates = handle_jsonrpc_line(
        json.dumps({"jsonrpc": "2.0", "id": 9, "method": "resources/templates/list"}),
        settings=settings,
    )
    assert res_templates is not None
    assert res_templates["result"]["resourceTemplates"][0]["uriTemplate"] == (
        "veritas://claims/{claim_id}"
    )

    for uri in (
        "veritas://audit/ledger",
        "veritas://policies/risk-matrix",
        "veritas://policies/corpus",
        "veritas://claims/CLM-MCP-1001",
        "veritas://runbooks/adjudication",
    ):
        res_read = handle_jsonrpc_line(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "resources/read",
                    "params": {"uri": uri},
                }
            ),
            settings=settings,
        )
        assert res_read is not None
        assert res_read["result"]["contents"][0]["uri"] == uri


async def test_sse_auth_chunked_10mb_guard_and_log_redaction(tmp_path: Path) -> None:
    """Verify SSE/messages auth (401/200), chunked >10MB (413), and ?apiKey=*** redaction."""
    settings = Settings(
        ENVIRONMENT="production",
        MCP_API_KEY="prod-secret-key",
        PLAN_SIGNING_SECRET="prod-signing-secret-12345",
        VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET="prod-webhook-secret-12345",
        MAX_PAYLOAD_SIZE_BYTES=1024,
        DB_PATH=tmp_path / "sse.db",
        AUDIT_LOG_DIR=tmp_path / "audit",
    )
    app = create_app(settings)

    access_logger = logging.getLogger("uvicorn.access")
    assert any(isinstance(f, SensitiveQueryParamFilter) for f in access_logger.filters)
    rec = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        '127.0.0.1 - "GET /v1/sse?apiKey=prod-secret-key HTTP/1.1" 200',
        (),
        None,
    )
    for flt in access_logger.filters:
        if isinstance(flt, SensitiveQueryParamFilter):
            flt.filter(rec)
    assert "prod-secret-key" not in rec.getMessage()
    assert "apiKey=***" in rec.getMessage()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/v1/health")).status_code == 200
        assert (await client.get("/ready")).status_code == 200
        assert (await client.get("/v1/ready")).status_code == 200

        # Fail-closed 401 when missing or invalid key
        assert (await client.get("/v1/sse")).status_code == 401
        assert (await client.get("/sse?apiKey=wrong")).status_code == 401
        assert (
            await client.post(
                "/v1/messages",
                json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
            )
        ).status_code == 401

        # Authorized via Bearer, X-API-Key, and ?apiKey=
        for headers, url in (
            ({"Authorization": "Bearer prod-secret-key"}, "/v1/messages"),
            ({"X-API-Key": "prod-secret-key"}, "/messages"),
            ({}, "/v1/messages?apiKey=prod-secret-key"),
        ):
            ok = await client.post(
                url,
                headers=headers,
                json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
            )
            assert ok.status_code == 200
            assert ok.json()["result"] == {}

        # Streaming chunked body without Content-Length exceeding ceiling -> 413
        async def _oversized_chunks() -> AsyncIterator[bytes]:
            yield b'{"jsonrpc":"2.0","id":1,"method":"ping","pad":"'
            yield b"a" * 1200
            yield b'"}'

        chunked_resp = await client.post(
            "/v1/messages",
            headers={"X-API-Key": "prod-secret-key"},
            content=_oversized_chunks(),
        )
        assert chunked_resp.status_code == 413


def test_sse_graceful_shutdown_and_wal_checkpoint(tmp_path: Path) -> None:
    """Verify lifespan shutdown executes PRAGMA wal_checkpoint(TRUNCATE) cleanly."""
    db_path = tmp_path / "wal_drain.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("CREATE TABLE IF NOT EXISTS t (id INTEGER PRIMARY KEY, val TEXT);")
    conn.execute("INSERT INTO t (val) VALUES ('hello');")
    conn.commit()
    conn.close()

    settings = Settings(
        MCP_API_KEY="drain-key",
        REQUIRE_AUTH=True,
        DB_PATH=db_path,
        AUDIT_LOG_DIR=tmp_path / "audit",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        sse_resp = client.get("/sse?apiKey=drain-key")
        assert sse_resp.status_code == 200
        assert "event: endpoint" in sse_resp.text
        app.state.shutdown_event.set()

    assert wal_checkpoint_truncate(db_path) is True
