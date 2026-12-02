# Product Requirements Document (`docs/PRD.md`)

**Project:** Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)
**Version:** `1.0.0`
**Status:** Approved Baseline (Phase 0.2)

---

## 1. Product Vision & Success Metrics (KPIs)

`veritas-claims-rag-mcp` eliminates manual policy lookup bottlenecks, inconsistent deductible/co-insurance math, and ungrounded LLM hallucinations in enterprise insurance claims processing.

| KPI | Target | Enforcement Mechanism |
|---|---|---|
| **Deterministic Validation Latency** | `< 500ms` | Python `GuardrailEngine` + SQLite FTS5 / `numpy` retrieval |
| **Policy Citation Grounding** | `100%` verbatim clause citations for auto-approval | `citation_confidence >= 0.90` gate before `APPROVE_STANDARD_PAYOUT` |
| **PII Leakage Rate** | `0` unmasked PII fields in LLM prompts or logs | Pre-inference `PIIRedactor` + `SensitiveQueryParamFilter` |
| **Unauthorized Payouts** | `0` | Deterministic `ActionType` Enum allowlist + `QUARANTINE` fail-closed + HMAC-SHA256 |
| **Memory Footprint** | `<= 2048MB` RAM (`1750MB` watchdog) | SQLite FTS5 + `numpy` (~50MB RAM), 10MB body cap, `8192` token cap |

---

## 2. Functional Specifications (FS-1 to FS-8)

- **FS-1: Bounded Policy Document Ingestion:** Support UTF-8 Markdown/text and text-based PDFs (`pypdf`; OCR out of scope for v1). Chunk documents into `< 4,000` tokens/batch and store in SQLite FTS5 + `numpy` vector index.
- **FS-2: Hybrid RAG Retrieval:** Combine SQLite FTS5 BM25 keyword ranking with `numpy` dense cosine similarity to return verbatim policy coverage and exclusion clauses with confidence scores.
- **FS-3: PII Redaction & NFKC Normalization:** Normalize policy/claim IDs via `unicodedata.normalize("NFKC", val).strip().casefold()`. Mask SSN, driver's license, bank routing numbers, and DOB prior to LLM inference or SQLite/JSONL logging.
- **FS-4: 3-Tier AI Reasoning Cascade:**
  1. Primary: Google Gemini (`GEMINI_MODEL_NAME`, default `gemini-3.8-flash-high`, `thinkingBudget=2048`, `maxOutputTokens=8192`, OpenAPI 3.0 sanitized `responseSchema`).
  2. Secondary: OpenRouter (`openrouter/qwen-2.5-coder-32b-instruct`, `<think>` block stripping).
  3. Tertiary: Offline Deterministic Policy Rules (`$0.00` cost, `100%` uptime).
- **FS-5: Deterministic Payout & Adjudication Guardrails:**
  - `net_payout_usd = max(0.0, (min(claimed_amount_usd, coverage_limit_usd) - deductible_usd) * coinsurance_pct)` (`coinsurance_pct` optional, default `1.0`; depreciation/prior-payouts out of scope for v1).
  - Auto-approval (`APPROVE_STANDARD_PAYOUT`, `GREEN`, Risk 1) requires `net_payout_usd <= 2500.00`, `citation_confidence >= 0.90`, `policy_active == True`, and `missing_docs == False`.
  - SIU Fraud Referral (`REFER_SIU_FRAUD_INVESTIGATION`, `RED`, Risk 4) triggers if `anomaly_indicator_count >= 2`, duplicate claim hash within `30` days, OR claim filed within `14` days of policy inception.
  - Missing/corrupted `config/policy_mappings.json` raises `CatalogNotFoundError` and routes to Tertiary engine.
- **FS-6: 4-Tier Traffic-Light Risk Scoring & Quarantine:** Score every action `1–5` across `GREEN` (`#1b5e20`), `YELLOW` (`#b26a00`), `RED` (`#c62828`), and `QUARANTINE` (`#4a0007`). Quarantine any unlisted `ActionType`, prompt injection, or Risk `>= 3` action missing rollback/escalation steps.
- **FS-7: Cryptographic Sealing & Idempotency:** Seal every `AdjudicationPlan` with SHA-256 `plan_digest` and HMAC-SHA256 `plan_signature` over canonical JSON, enforcing `expires_at` (`TTL <= 300s`) and `plan_id` / `idempotency_key` deduplication.
- **FS-8: Dual-Transport MCP & CLI:** Expose `ingest_policy_document`, `adjudicate_claim`, and `get_claims_audit_summary` over `stdio` JSON-RPC 2.0, authenticated FastAPI `/v1/sse` + `/v1/messages`, and Click CLI (`veritas-claims-rag-mcp`).

---

## 3. Edge Cases & Out-of-Scope Boundaries (v1)

- **Out of Scope for v1:** OCR for scanned image PDFs, depreciation schedules, prior-payout aggregation, and external paid vector SaaS databases.
- **Edge Cases Handled:** Oversized payloads (`> 10MB` -> HTTP 413 / JSON-RPC `-32600`), expired/replayed plans (`current_time >= expires_at` -> fail-closed), Unicode homoglyph bypasses (NFKC normalization), and `*.db-wal > 50MB` (auto `PRAGMA wal_checkpoint(TRUNCATE)`).
