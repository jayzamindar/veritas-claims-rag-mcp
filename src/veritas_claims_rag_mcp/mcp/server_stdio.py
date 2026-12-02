"""Line-delimited stdio JSON-RPC 2.0 MCP server with UTF-8 framing and 10MB ceiling."""

from __future__ import annotations

import io
import json
import logging
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any, BinaryIO, TextIO

from veritas_claims_rag_mcp import __version__
from veritas_claims_rag_mcp.config import Settings, get_settings
from veritas_claims_rag_mcp.guardrails.catalog import load_policy_catalog
from veritas_claims_rag_mcp.guardrails.quarantine import GuardrailEngine
from veritas_claims_rag_mcp.guardrails.risk_scorer import score_action_risk
from veritas_claims_rag_mcp.heuristics.engine import HeuristicsEngine
from veritas_claims_rag_mcp.ledger.store import AuditLedgerStore
from veritas_claims_rag_mcp.models.claims import ClaimIntake
from veritas_claims_rag_mcp.models.enums import TIER_COLORS, VALID_ACTION_TYPES
from veritas_claims_rag_mcp.rag.ingestor import PolicyIngestor
from veritas_claims_rag_mcp.rag.pii_redactor import redact_claim_intake
from veritas_claims_rag_mcp.rag.retriever import HybridRetriever

MCP_PROTOCOL_VERSION = "2024-11-05"
DEFAULT_MAX_PAYLOAD_BYTES = 10_485_760
_READ_CHUNK_BYTES = 65_536

_LOGGER = logging.getLogger("veritas_claims_rag_mcp.mcp.stdio")
if not _LOGGER.handlers:
    _stderr_handler = logging.StreamHandler(sys.stderr)
    _stderr_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )
    _LOGGER.addHandler(_stderr_handler)
    _LOGGER.propagate = False


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": code, "message": message},
    }


def _jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": result,
    }


def _build_store(settings: Settings) -> AuditLedgerStore:
    return AuditLedgerStore(
        db_path=settings.DB_PATH,
        audit_log_dir=settings.AUDIT_LOG_DIR,
        signing_secret=settings.PLAN_SIGNING_SECRET or "local-dev-ephemeral-secret",
        filelock_timeout_sec=settings.FILELOCK_TIMEOUT_SEC,
    )


def _compute_audit_summary(settings: Settings, limit: int = 1000) -> dict[str, Any]:
    store = _build_store(settings)
    events = store.list_events(limit=limit)
    action_counts: dict[str, int] = {}
    tier_counts: dict[str, int] = {}
    quarantined_count = 0
    total_net_payout_usd = 0.0
    distinct_plans: set[str] = set()

    for event in events:
        distinct_plans.add(event.plan_id)
        action_counts[event.action_type] = action_counts.get(event.action_type, 0) + 1
        tier_counts[event.tier] = tier_counts.get(event.tier, 0) + 1
        if event.quarantined:
            quarantined_count += 1

    for pid in distinct_plans:
        plan = store.get_plan_by_id(pid)
        if plan is not None:
            net_val = plan.execution_payload.payout_calculation.net_payout_usd
            total_net_payout_usd = round(total_net_payout_usd + net_val, 2)

    return {
        "total_events": len(events),
        "total_plans": len(distinct_plans),
        "quarantined_count": quarantined_count,
        "total_net_payout_usd": total_net_payout_usd,
        "action_counts": action_counts,
        "tier_counts": tier_counts,
    }


def _build_risk_matrix_payload() -> dict[str, Any]:
    actions: list[dict[str, Any]] = []
    for action in sorted(VALID_ACTION_TYPES):
        score, tier, color = score_action_risk(action)
        actions.append(
            {
                "action_type": action,
                "risk_score": score,
                "tier": tier,
                "tier_color": color,
                "mandatory_mitigation_required": score >= 3,
            }
        )
    return {
        "scale": "1-5",
        "tiers": TIER_COLORS,
        "auto_approve_ceiling_usd": 2500.00,
        "min_citation_confidence": 0.90,
        "actions": actions,
    }


def _build_adjudication_runbook_markdown(
    claim_id: str | None = None,
    policy_type: str | None = None,
) -> str:
    target_claim = claim_id or "<CLAIM_ID>"
    target_policy = policy_type or "auto | homeowners | renters | commercial_property"
    return (
        f"# Veritas Claims Adjudication Runbook ({target_claim})\n\n"
        f"**Policy Scope:** `{target_policy}`\n\n"
        "1. **PII Redaction:** Redact SSN, email, phone, and street address via "
        "`redact_claim_intake()` before reasoning or persistence.\n"
        "2. **Hybrid RAG Retrieval:** Query `search_policy_corpus` for relevant coverage "
        "clauses and exclusions.\n"
        "3. **Adjudication & Guardrails:** Call `adjudicate_claim` (use `dry_run=true` "
        "to preview). `GuardrailEngine` deterministically overwrites payout math, "
        "adjudication notice, citations, and rollback plans.\n"
        "4. **4-Tier HITL Governance:** `GREEN` (score 1, <= $2,500) auto-approves; "
        "`YELLOW` (score 2) requests docs or denies exclusions; `RED` (score 3-4) "
        "escalates to adjuster or SIU; `QUARANTINE` (score 5) fails closed.\n"
    )


def _handle_tool_call(
    req_id: Any,
    params: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    tool_name = params.get("name")
    arguments = params.get("arguments") or {}
    if not isinstance(arguments, dict):
        return _jsonrpc_error(req_id, -32602, "Invalid params: arguments must be an object.")

    if tool_name == "ingest_policy_document":
        section = str(arguments.get("section", "policy"))
        file_path_raw = arguments.get("file_path")
        content_raw = arguments.get("content")
        ingestor = PolicyIngestor()
        try:
            if file_path_raw:
                target_path = Path(str(file_path_raw))
                batches = ingestor.ingest_file(target_path, section=section)
                source_label = str(target_path)
            elif isinstance(content_raw, str) and content_raw.strip():
                source_label = str(arguments.get("source_path", "inline_policy.md"))
                chunks = ingestor.chunk_text(
                    content_raw,
                    source_path=source_label,
                    section=section,
                )
                batches = ingestor.batch_chunks(chunks)
            else:
                return _jsonrpc_error(
                    req_id,
                    -32602,
                    "Invalid params: provide 'file_path' or non-empty 'content'.",
                )
        except Exception as exc:
            return _jsonrpc_error(req_id, -32602, f"Policy ingestion failed: {exc}")

        retriever = HybridRetriever(db_path=settings.DB_PATH)
        total_chunks = 0
        try:
            for batch in batches:
                total_chunks += retriever.index_chunks(batch)
        finally:
            retriever.close()

        return _jsonrpc_result(
            req_id,
            {
                "source": source_label,
                "batches_indexed": len(batches),
                "chunks_indexed": total_chunks,
            },
        )

    if tool_name == "adjudicate_claim":
        claim_payload = arguments.get("claim")
        if not isinstance(claim_payload, dict):
            return _jsonrpc_error(req_id, -32602, "Invalid params: 'claim' object is required.")
        dry_run = bool(arguments.get("dry_run", False))
        plan_id_raw = arguments.get("plan_id") or arguments.get("idempotency_key")
        plan_id = str(plan_id_raw) if plan_id_raw is not None else None
        try:
            claim = redact_claim_intake(ClaimIntake.model_validate(claim_payload))
            decision = HeuristicsEngine().evaluate(claim)
            plan = GuardrailEngine().enforce_decision(claim, decision, plan_id=plan_id)
        except Exception as exc:
            return _jsonrpc_error(req_id, -32602, f"Claim adjudication validation failed: {exc}")

        if not dry_run:
            store = _build_store(settings)
            plan = store.record_plan(plan, engine_used="tertiary")

        return _jsonrpc_result(
            req_id,
            {
                "dry_run": dry_run,
                "plan": plan.model_dump(mode="json"),
            },
        )

    if tool_name == "get_claims_audit_summary":
        limit_raw = arguments.get("limit", 1000)
        try:
            limit = max(1, min(int(limit_raw), 10000))
        except (TypeError, ValueError):
            return _jsonrpc_error(req_id, -32602, "Invalid params: 'limit' must be an integer.")
        summary = _compute_audit_summary(settings, limit=limit)
        return _jsonrpc_result(req_id, summary)

    if tool_name == "search_policy_corpus":
        query = str(arguments.get("query", "")).strip()
        top_k = int(arguments.get("top_k", 5))
        if not query:
            return _jsonrpc_error(req_id, -32602, "Invalid params: 'query' must be non-empty.")
        retriever = HybridRetriever(db_path=settings.DB_PATH)
        try:
            retrieved = retriever.search(query=query, top_k=top_k)
        finally:
            retriever.close()
        return _jsonrpc_result(
            req_id,
            {"results": [chunk.model_dump(mode="json") for chunk in retrieved]},
        )

    return _jsonrpc_error(req_id, -32601, f"Unknown tool: {tool_name}")


def _handle_prompt_get(req_id: Any, params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name")
    arguments = params.get("arguments") or {}
    if not isinstance(arguments, dict):
        return _jsonrpc_error(req_id, -32602, "Invalid params: arguments must be an object.")

    if name == "veritas_claims_adjudication_runbook":
        claim_id = str(arguments["claim_id"]) if arguments.get("claim_id") else None
        policy_type = str(arguments["policy_type"]) if arguments.get("policy_type") else None
        text = _build_adjudication_runbook_markdown(claim_id=claim_id, policy_type=policy_type)
        return _jsonrpc_result(
            req_id,
            {
                "description": "Step-by-step claims adjudication runbook for agents.",
                "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
            },
        )

    if name == "adjudication_rollback_procedure":
        plan_id = str(arguments.get("plan_id", "<PLAN_ID>"))
        reason = str(arguments.get("reason", "Manual escalation or guardrail override"))
        text = (
            f"# Adjudication Rollback & Escalation Procedure\n\n"
            f"- **Target Plan ID:** `{plan_id}`\n"
            f"- **Trigger Reason:** {reason}\n\n"
            "1. Quarantine or halt automated payout disbursement immediately.\n"
            "2. Verify `plan_signature` and `plan_digest` in the SQLite audit ledger.\n"
            "3. Re-route claim to Senior Adjuster (`ESCALATE_ADJUSTER_REVIEW`) or "
            "SIU (`REFER_SIU_FRAUD_INVESTIGATION`) with preserved audit trail.\n"
        )
        return _jsonrpc_result(
            req_id,
            {
                "description": "Emergency adjudication reversal and escalation prompt.",
                "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
            },
        )

    return _jsonrpc_error(req_id, -32602, f"Unknown prompt: {name}")


def _handle_resource_read(
    req_id: Any,
    params: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    uri = params.get("uri")
    if not isinstance(uri, str) or not uri.startswith("veritas://"):
        return _jsonrpc_error(req_id, -32602, "Invalid params: 'veritas://' URI required.")

    if uri == "veritas://audit/ledger":
        payload = _compute_audit_summary(settings)
        return _jsonrpc_result(
            req_id,
            {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": json.dumps(payload, indent=2, ensure_ascii=False),
                    }
                ]
            },
        )

    if uri == "veritas://policies/risk-matrix":
        payload = _build_risk_matrix_payload()
        return _jsonrpc_result(
            req_id,
            {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": json.dumps(payload, indent=2, ensure_ascii=False),
                    }
                ]
            },
        )

    if uri == "veritas://policies/corpus":
        catalog = load_policy_catalog()
        serialized = {key: entry.model_dump(mode="json") for key, entry in catalog.items()}
        return _jsonrpc_result(
            req_id,
            {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": json.dumps(serialized, indent=2, ensure_ascii=False),
                    }
                ]
            },
        )

    if uri == "veritas://runbooks/adjudication":
        return _jsonrpc_result(
            req_id,
            {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "text/markdown",
                        "text": _build_adjudication_runbook_markdown(),
                    }
                ]
            },
        )

    if uri.startswith("veritas://claims/"):
        claim_id = uri.removeprefix("veritas://claims/").strip()
        if not claim_id or "{" in claim_id:
            return _jsonrpc_error(req_id, -32602, f"Invalid claim URI: {uri}")
        store = _build_store(settings)
        matching_events = [
            e.model_dump(mode="json")
            for e in store.list_events(limit=1000)
            if e.claim_id == claim_id
        ]
        claim_payload: dict[str, Any] = {
            "claim_id": claim_id,
            "status": "found" if matching_events else "not_found",
            "events": matching_events,
        }
        return _jsonrpc_result(
            req_id,
            {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": json.dumps(claim_payload, indent=2, ensure_ascii=False),
                    }
                ]
            },
        )

    return _jsonrpc_error(req_id, -32602, f"Unknown resource URI: {uri}")


def handle_jsonrpc_line(
    raw_line: str | bytes,
    max_payload_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 line and return the response dictionary."""
    if isinstance(raw_line, bytes):
        if len(raw_line) > max_payload_bytes:
            return _jsonrpc_error(None, -32600, "Payload exceeds 10MB ceiling.")
        try:
            decoded_line = raw_line.decode("utf-8")
        except UnicodeDecodeError:
            return _jsonrpc_error(None, -32700, "Parse error: invalid UTF-8 sequence.")
    else:
        if len(raw_line.encode("utf-8")) > max_payload_bytes:
            return _jsonrpc_error(None, -32600, "Payload exceeds 10MB ceiling.")
        decoded_line = raw_line

    stripped = decoded_line.strip()
    if not stripped:
        return None

    try:
        request = json.loads(stripped)
    except json.JSONDecodeError:
        return _jsonrpc_error(None, -32700, "Parse error: invalid JSON.")

    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
        return _jsonrpc_error(None, -32600, "Invalid Request: expected JSON-RPC 2.0 object.")

    req_id = request.get("id")
    method = request.get("method")
    params = request.get("params") or {}
    if not isinstance(params, dict):
        return _jsonrpc_error(req_id, -32602, "Invalid params: expected JSON object.")

    if isinstance(method, str) and method.startswith("notifications/") and req_id is None:
        return None

    if method == "initialize":
        client_version = str(params.get("protocolVersion", MCP_PROTOCOL_VERSION))
        if not client_version.startswith("2024-"):
            return _jsonrpc_error(
                req_id,
                -32602,
                f"Incompatible protocolVersion '{client_version}'; expected 2024-xx-xx.",
            )
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "serverInfo": {
                    "name": "veritas-claims-rag-mcp",
                    "version": __version__,
                },
                "capabilities": {
                    "tools": {},
                    "prompts": {},
                    "resources": {},
                },
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    if method == "tools/list":
        return _jsonrpc_result(
            req_id,
            {
                "tools": [
                    {
                        "name": "ingest_policy_document",
                        "description": (
                            "Index UTF-8 Markdown/text or text-based PDFs into SQLite FTS5 "
                            "+ dense vector store (< 4,000 tokens/batch)."
                        ),
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "file_path": {"type": "string"},
                                "content": {"type": "string"},
                                "source_path": {"type": "string"},
                                "section": {"type": "string"},
                            },
                        },
                    },
                    {
                        "name": "adjudicate_claim",
                        "description": (
                            "Evaluate PII-redacted claims against policy clauses and "
                            "return a signed adjudication plan."
                        ),
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "claim": {"type": "object"},
                                "dry_run": {"type": "boolean"},
                                "plan_id": {"type": "string"},
                            },
                            "required": ["claim"],
                        },
                    },
                    {
                        "name": "get_claims_audit_summary",
                        "description": "Return cumulative audit ledger metrics.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "limit": {"type": "integer"},
                            },
                        },
                    },
                    {
                        "name": "search_policy_corpus",
                        "description": "Search ingested policy clauses via SQLite FTS5 + numpy.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "query": {"type": "string"},
                                "top_k": {"type": "integer"},
                            },
                            "required": ["query"],
                        },
                    },
                ]
            },
        )

    if method == "tools/call":
        return _handle_tool_call(req_id, params, settings or get_settings())

    if method == "prompts/list":
        return _jsonrpc_result(
            req_id,
            {
                "prompts": [
                    {
                        "name": "veritas_claims_adjudication_runbook",
                        "description": "Step-by-step claims adjudication runbook for agents.",
                        "arguments": [
                            {
                                "name": "claim_id",
                                "description": "Redacted claim identifier",
                                "required": False,
                            },
                            {
                                "name": "policy_type",
                                "description": "Policy category",
                                "required": False,
                            },
                        ],
                    },
                    {
                        "name": "adjudication_rollback_procedure",
                        "description": "Emergency adjudication reversal/escalation prompt.",
                        "arguments": [
                            {
                                "name": "plan_id",
                                "description": "Signed AdjudicationPlan ID",
                                "required": True,
                            },
                            {
                                "name": "reason",
                                "description": "Rollback or escalation trigger",
                                "required": False,
                            },
                        ],
                    },
                ]
            },
        )

    if method == "prompts/get":
        return _handle_prompt_get(req_id, params)

    if method == "resources/list":
        return _jsonrpc_result(
            req_id,
            {
                "resources": [
                    {
                        "uri": "veritas://audit/ledger",
                        "name": "Audit Ledger",
                        "mimeType": "application/json",
                    },
                    {
                        "uri": "veritas://policies/risk-matrix",
                        "name": "4-Tier Risk Matrix",
                        "mimeType": "application/json",
                    },
                    {
                        "uri": "veritas://policies/corpus",
                        "name": "Policy Corpus",
                        "mimeType": "application/json",
                    },
                    {
                        "uri": "veritas://runbooks/adjudication",
                        "name": "Adjudication Runbooks",
                        "mimeType": "text/markdown",
                    },
                ]
            },
        )

    if method == "resources/templates/list":
        return _jsonrpc_result(
            req_id,
            {
                "resourceTemplates": [
                    {
                        "uriTemplate": "veritas://claims/{claim_id}",
                        "name": "Claim Intake & Adjudication Status",
                        "mimeType": "application/json",
                    }
                ]
            },
        )

    if method == "resources/read":
        return _handle_resource_read(req_id, params, settings or get_settings())

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")


def _iter_raw_lines(
    in_stream: BinaryIO | TextIO,
    max_payload_bytes: int,
) -> Iterator[tuple[bool, bytes]]:
    """Accumulate raw bytes to newline boundaries before UTF-8 decoding."""
    buffer = bytearray()
    oversized = False

    while True:
        try:
            chunk_raw = in_stream.read(_READ_CHUNK_BYTES)
        except EOFError:
            break

        if not chunk_raw:
            break

        if isinstance(chunk_raw, bytes):
            chunk = chunk_raw
        elif isinstance(chunk_raw, str):
            chunk = chunk_raw.encode("utf-8")
        else:
            chunk = bytes(chunk_raw)

        start = 0
        while True:
            nl_idx = chunk.find(b"\n", start)
            if nl_idx == -1:
                segment = chunk[start:]
                if not oversized:
                    if len(buffer) + len(segment) > max_payload_bytes:
                        oversized = True
                        buffer.clear()
                    else:
                        buffer.extend(segment)
                break

            segment = chunk[start:nl_idx]
            if oversized or len(buffer) + len(segment) > max_payload_bytes:
                yield (True, b"")
            else:
                buffer.extend(segment)
                yield (False, bytes(buffer))
            buffer.clear()
            oversized = False
            start = nl_idx + 1

    if oversized:
        yield (True, b"")
    elif buffer:
        yield (len(buffer) > max_payload_bytes, bytes(buffer))


def _write_json_line(out_stream: BinaryIO | TextIO, payload: dict[str, Any]) -> None:
    serialized = json.dumps(payload, ensure_ascii=False) + "\n"
    if isinstance(out_stream, io.TextIOBase):
        out_stream.write(serialized)
    else:
        binary_out: Any = out_stream
        binary_out.write(serialized.encode("utf-8"))
    out_stream.flush()


def run_stdio_server(
    stdin: BinaryIO | TextIO | None = None,
    stdout: BinaryIO | TextIO | None = None,
    max_payload_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
    settings: Settings | None = None,
) -> int:
    """Run line-delimited JSON-RPC 2.0 stdio loop with UTF-8 buffering and 10MB cap."""
    in_stream: BinaryIO | TextIO = (
        stdin if stdin is not None else getattr(sys.stdin, "buffer", sys.stdin)
    )
    out_stream: BinaryIO | TextIO = (
        stdout if stdout is not None else getattr(sys.stdout, "buffer", sys.stdout)
    )
    cfg = settings or get_settings()

    try:
        for oversized, raw_line in _iter_raw_lines(in_stream, max_payload_bytes=max_payload_bytes):
            if oversized:
                response: dict[str, Any] | None = _jsonrpc_error(
                    None, -32600, "Payload exceeds 10MB ceiling."
                )
            else:
                response = handle_jsonrpc_line(
                    raw_line,
                    max_payload_bytes=max_payload_bytes,
                    settings=cfg,
                )
            if response is not None:
                _write_json_line(out_stream, response)
    except (BrokenPipeError, EOFError):
        _LOGGER.debug("Stdio MCP transport disconnected cleanly.")
        return 0
    return 0


__all__ = [
    "DEFAULT_MAX_PAYLOAD_BYTES",
    "MCP_PROTOCOL_VERSION",
    "handle_jsonrpc_line",
    "run_stdio_server",
]
