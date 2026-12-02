# Technical Requirements Document (`docs/TRD.md`)

**Project:** Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)
**Version:** `1.0.0`
**Status:** Approved Baseline (Phase 0.3)

---

## 1. Canonical Domain Contracts (Pydantic v2)

All data contracts must enforce `model_config = ConfigDict(extra="forbid", frozen=True)`.

### 1.1 `ActionType` Enum & 4-Tier Traffic-Light Matrix
```python
ActionType = Literal[
    "APPROVE_STANDARD_PAYOUT",
    "REQUEST_SUPPORTING_DOCS",
    "ESCALATE_ADJUSTER_REVIEW",
    "REFER_SIU_FRAUD_INVESTIGATION",
    "DENY_POLICY_EXCLUSION",
    "QUARANTINE_CLAIM",
]
```

| Tier | Hex Color | Risk Score | Allowed `ActionType` | Mandatory Conditions / Mitigations |
|---|---|---|---|---|
| `GREEN` | `#1b5e20` | `1` | `APPROVE_STANDARD_PAYOUT` | `net_payout_usd <= 2500.00`, `citation_confidence >= 0.90`, `policy_active == True`, `missing_docs == False` |
| `YELLOW` | `#b26a00` | `2` | `REQUEST_SUPPORTING_DOCS`, `DENY_POLICY_EXCLUSION` | Explicit missing-doc list or verbatim exclusion clause citation |
| `RED` | `#c62828` | `3–4` | `ESCALATE_ADJUSTER_REVIEW` (3), `REFER_SIU_FRAUD_INVESTIGATION` (4) | Mandatory human adjuster/SIU escalation & rollback steps |
| `QUARANTINE` | `#4a0007` | `5` | `QUARANTINE_CLAIM` | Unlisted action, prompt injection, invalid policy, or Risk `>= 3` missing rollback |

### 1.2 Deterministic Payout & SIU Fraud Formulas
- **Payout Formula:**
  `net_payout_usd = max(0.0, (min(claimed_amount_usd, coverage_limit_usd) - deductible_usd) * coinsurance_pct)`
  where `0.0 < coinsurance_pct <= 1.0` (optional field, default `1.0`).
- **SIU Referral Trigger (`REFER_SIU_FRAUD_INVESTIGATION`, Risk 4):**
  `anomaly_indicator_count >= 2` OR `duplicate_claim_within_days <= 30` OR `days_since_policy_inception <= 14`.
- **Execution Payload Overwrite:** `GuardrailEngine` unconditionally overwrites `execution_payload["payout_calculation"]`, `execution_payload["adjudication_notice"]`, `execution_payload["pii_redaction_summary"]`, `execution_payload["clause_citations"]`, and `execution_payload["rollback"]`.

---

## 2. Cryptographic Integrity, Canonical Serialization & Anti-Replay

- **Canonical JSON Serialization:**
  `json.dumps(plan.model_dump(mode="json", exclude={"plan_digest", "plan_signature"}), sort_keys=True, separators=(",", ":"), ensure_ascii=False)`
- **Digest & Signature:**
  - `plan_digest`: lowercase hex `hashlib.sha256(canonical_bytes).hexdigest()`
  - `plan_signature`: lowercase hex `hmac.new(secret_bytes, canonical_bytes, hashlib.sha256).hexdigest()`
- **Verification:** Constant-time `hmac.compare_digest(expected, actual)` + `current_time < expires_at` (`issued_at` to `expires_at` TTL `<= 300` seconds) + unique `plan_id` / `idempotency_key` deduplication.
- **Fail-Closed Startup:** `ENVIRONMENT=production` with missing/empty/default `PLAN_SIGNING_SECRET` or `VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET` raises `RuntimeError`.

---

## 3. AI Reasoner & OpenAPI 3.0 Schema Sanitization

- **Primary Model:** `GEMINI_MODEL_NAME` (default `gemini-3.8-flash-high`), `thinkingConfig.thinkingBudget = 2048` (`GEMINI_THINKING_BUDGET`), `maxOutputTokens = 8192`.
- **Schema Sanitizer (`clean_gemini_schema()`):**
  - Inline `$defs` / `$ref`, collapse `anyOf` nullables to `{"type": "...", "nullable": True}`, restrict keys to `ALLOWED_GEMINI_FIELDS = {"type", "description", "nullable", "enum", "properties", "items", "required", "title"}`, and exclude `execution_payload`.
- **Circuit Breakers:** `MAX_SESSION_TOKEN_BUDGET = 500_000`, `DAILY_API_COST_LIMIT_USD = 10.00`, RAM watchdog `1750MB` (85–88% of `2048MB` ceiling).
- **Prompt Injection Defense:** Wrap untrusted claim/document text in `<untrusted_telemetry_data>` XML delimiters; enforce `Path.is_relative_to(prompts_dir)` in prompt loaders.

---

## 4. Dual-Transport MCP, Auth & Persistence Specs

- **Payload Ceiling:** `10MB` (`10,485,760` bytes) enforced via `Content-Length` fast-path + streaming chunk byte counter (HTTP 413 / JSON-RPC `-32600`).
- **Authentication:** `Authorization: Bearer <key>`, `X-API-Key: <key>`, or `?apiKey=<key>` compared via `hmac.compare_digest()`; `SensitiveQueryParamFilter` redacts `?apiKey=***`.
- **Endpoints:** `/v1/health`, `/v1/ready`, `/v1/sse`, `/v1/messages` (+ root aliases `/health`, `/ready`, `/sse`, `/messages`). Protocol negotiation returns `protocolVersion: "2024-11-05"` (rejects incompatible major versions with `-32602`).
- **MCP Resources (`veritas://`):** `veritas://audit/ledger`, `veritas://policies/risk-matrix`, `veritas://policies/corpus`, `veritas://claims/{claim_id}`, `veritas://runbooks/adjudication`.
- **SQLite WAL & Hybrid RAG:** `PRAGMA journal_mode=WAL;`, `PRAGMA busy_timeout = 5000;`, `PRAGMA user_version` migrations; per-operation `filelock.FileLock(..., timeout=FILELOCK_TIMEOUT_SEC)` on WRITES offloaded via `asyncio.to_thread()`; lock-free MVCC on READS.
