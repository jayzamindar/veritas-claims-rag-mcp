# Principal Architect Cheatsheet (`CHEATSHEET.md`)

**Project:** Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)

---

## 1. 45-Second Screen-Share Opening Hook

> "`veritas-claims-rag-mcp` is an enterprise insurance claims adjudication engine built on a 3-tier AI resilience cascade—Gemini 3.8 Flash High, OpenRouter Qwen 2.5 Coder 32B, and offline deterministic policy rules—paired with a ~50MB SQLite FTS5 + `numpy` hybrid RAG store. Every claim is NFKC-normalized and PII-redacted before inference, scored across a 4-tier Traffic-Light HITL matrix (`GREEN`, `YELLOW`, `RED`, `QUARANTINE`), deterministically overwritten in Python for deductible/co-insurance payout math, and sealed with canonical HMAC-SHA256 over a `300s` anti-replay TTL."

---

## 2. Quick-Recall Module & Terminology Table

| Module / Concept | Responsibility | Key Invariant |
|---|---|---|
| `models/` | Pydantic v2 contracts (`ActionType`, `AdjudicationPlan`) | `ConfigDict(extra="forbid", frozen=True)` |
| `rag/` | `pypdf` + UTF-8 ingestion, `PIIRedactor`, SQLite FTS5 + `numpy` | `< 4,000` tokens/batch; masks SSN/DL/routing/DOB |
| `guardrails/` | 4-tier risk scoring, `GuardrailEngine`, payout math, HMAC | Unconditional `execution_payload` overwrite; `TTL <= 300s` |
| `reasoner/` | Gemini -> OpenRouter -> Rules cascade, `clean_gemini_schema()` | `maxOutputTokens=8192`, `thinkingBudget=2048`, `1750MB` RAM watch |
| `ledger/` | SQLite WAL + daily JSONL (`50MB`/file, `500MB`/`30d` cap) | Write-only per-op `filelock.FileLock` + `asyncio.to_thread()` |
| `mcp/` | `stdio` JSON-RPC 2.0 & FastAPI `/v1/sse` | Dual-layer `10MB` body cap, `hmac.compare_digest()` |

---

## 3. Architectural Trade-Off Defenses

- **SQLite FTS5 + `numpy` vs. Chroma/PyTorch:** Avoids `500–900MB` PyTorch RAM overhead, keeping total memory well below the `2048MB` container ceiling and `1750MB` watchdog.
- **Typed State Machine vs. CrewAI/AutoGen:** Guarantees `< 500ms` deterministic policy validation and strict `ActionType` Enum allowlist enforcement without unbounded multi-agent token loops.
- **Write-Only `FileLock` + MVCC Reads:** Prevents Windows FD conflicts and eliminates reader/writer starvation on `/v1/sse` + `veritas://audit/ledger` queries.

---

## 4. 12 Principal AI Architect & Security Interview Q&As

1. **How do you prevent LLM payout math hallucinations?** `GuardrailEngine` unconditionally overwrites `execution_payload["payout_calculation"]` and `adjudication_notice` using Python (`max(0.0, (min(claimed, limit) - deductible) * coinsurance_pct)`).
2. **How do you stop prompt injection in claim narratives?** Untrusted text is wrapped in `<untrusted_telemetry_data>` delimiters, normalized via NFKC, and any unlisted `ActionType` triggers `QUARANTINE_CLAIM` (Risk 5).
3. **Why canonical JSON for HMAC-SHA256?** Standard `json.dumps()` varies whitespace/key order; `sort_keys=True, separators=(",", ":"), ensure_ascii=False` guarantees deterministic byte-for-byte verification.
4. **How do you prevent replay attacks?** Every `AdjudicationPlan` embeds `issued_at`, `expires_at` (`<= 300s`), and a monotonic `plan_id` / `idempotency_key` checked before state mutation.
5. **How does the `10MB` payload defense handle chunked encoding?** Fast-path checks `Content-Length > 10,485,760`, and a streaming byte counter aborts `Transfer-Encoding: chunked` mid-stream with HTTP 413 before heap buffering.
6. **How do you prevent SQLite locks from blocking FastAPI `/v1/sse`?** Writes use per-operation `filelock.FileLock` inside `asyncio.to_thread()`; reads bypass `filelock` via SQLite WAL MVCC.
7. **What happens if Gemini returns `429` or invalid Protobuf `responseSchema`?** Exponential backoff (3 attempts) cascades to OpenRouter (`<think>` stripping), then to offline Deterministic Policy Rules.
8. **How do you ensure Gemini `responseSchema` never breaks Google's Protobuf parser?** `clean_gemini_schema()` inlines `$defs`/`$ref`, collapses `anyOf` nullables, strips `$schema`/`additionalProperties`, and excludes `execution_payload`.
9. **What triggers `REFER_SIU_FRAUD_INVESTIGATION`?** `anomaly_indicator_count >= 2`, duplicate claim hash within `30` days, OR claim filed within `14` days of policy inception.
10. **How do you prevent API key leaks in logs?** `SensitiveQueryParamFilter` masks `?apiKey=...` to `?apiKey=***` on `uvicorn.access`, and `PIIRedactor` masks SSN/DL/routing/DOB before logging.
11. **What if `config/policy_mappings.json` is missing?** Raises `CatalogNotFoundError` and routes to Tertiary Deterministic Rules—never silently defaulting to `$0.0` payout.
12. **How do you bound LLM cost and session runaway?** `MAX_SESSION_TOKEN_BUDGET=500_000` and `DAILY_API_COST_LIMIT_USD=10.00` trip a circuit breaker that fails over to `$0.00` offline rules.

---

## 5. Final Build Token & Cost Summary (`v1.0.0`)

- **Initial Estimate:** `1,755,000` Input / `248,000` Output tokens (`$1.15` USD at `$0.30 / $2.50` per 1M).
- **Final Cumulative Actual:** `631,900` Input / `124,000` Output tokens (`$0.49` USD — `57.4%` under budget).
