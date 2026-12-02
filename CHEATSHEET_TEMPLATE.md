# {{PROJECT_TITLE}} — Executive & Principal Architect Study Cheatsheet

> **Project ID:** `{{PROJECT_ID}}` | **Package:** `src/{{PACKAGE_NAME}}/` | **MCP URI:** `{{MCP_URI_PREFIX}}://`
> **Deployment Target:** {{DEPLOY_TARGET_LABEL}} | **RAM Ceiling:** {{MAX_MEMORY_MB}}MB | **Max Output:** {{MAX_OUTPUT_TOKENS}} tokens | **Audit DB:** `data/{{DB_PREFIX}}_ledger.db`

---

## 1. 45-Second Screen-Share Opening Hook

Use this 4-step walkthrough when presenting `{{PROJECT_TITLE}}` in an architecture review, executive demo, or technical interview:

1. **Problem & Risk Boundary (10s):**
   > *"{{PROJECT_TITLE}} is an autonomous AI system built in Python 3.13+ that never lets an LLM execute unvalidated or hallucinated actions. Every proposed operation must pass a strict `ActionType` Literal Enum allowlist and a 1–5 safety risk score."*
2. **Deterministic Guardrail & Crypto Seal (15s):**
   > *"Before any action is persisted or dispatched, our `GuardrailEngine` deterministically overwrites the execution payload in Python—zero LLM-synthesized commands—and seals the frozen Pydantic v2 plan with a canonical-JSON HMAC-SHA256 signature and a `<=300s` anti-replay TTL."*
3. **Resilience & Resource Isolation (10s):**
   > *"On the inference path, we run a 3-tier cascade—Primary Gemini with constrained decoding, Secondary OpenRouter fallback, and a 100% offline Deterministic Heuristics engine—protected by a {{MAX_MEMORY_MB}}MB RAM watchdog and a dual-layer 10MB streaming payload cap."*
4. **Concurrency & Auditability (10s):**
   > *"State is persisted in SQLite WAL mode with per-operation `FileLock` writes and non-blocking MVCC reads, backed by OpenTelemetry traces and secret-scrubbed JSONL audit logs."*

---

## 2. Quick-Recall Module & Architecture Map

| Module (`src/{{PACKAGE_NAME}}/`) | Core Responsibility | Non-Negotiable Security / SRE Invariant |
|---|---|---|
| `config.py` | Fail-closed settings, secrets, and resource limits | Fails closed (`RuntimeError`) in production if signing/webhook/API secrets are missing or default |
| `models/` | Frozen Pydantic v2 contracts & input normalization | `ConfigDict(extra="forbid", frozen=True)` + Unicode NFKC normalization |
| `guardrails/` | `ActionType` Enum allowlist, payload overwrite, HMAC & quarantine | Rejects unknown enums (`INVALID_ACTION_ENUM_TYPE`), quarantines Risk >= 3 without rollback, overwrites execution payloads deterministically |
| `heuristics/` | Offline deterministic rule engine & static catalog | Raises `CatalogNotFoundError` on missing/corrupt catalog; guarantees 100% offline CI/CD uptime |
| `reasoner/` | Primary Gemini + OpenRouter cascade & RAM watchdog | `maxOutputTokens={{MAX_OUTPUT_TOKENS}}`, strips `<think>` tags on fallback, drops turn before breaching {{MAX_MEMORY_MB}}MB RAM |
| `ledger/` | SQLite WAL persistent store & JSONL rotation | `PRAGMA journal_mode=WAL;`, per-op `filelock.FileLock` for writes, lock-free MVCC reads, `idempotency_key` deduplication |
| `mcp/` | Dual-transport gateway (`stdio` JSON-RPC 2.0 & Starlette SSE) | Timing-safe `hmac.compare_digest()` auth, `SensitiveQueryParamFilter`, 10MB streaming body cap (HTTP 413) |
| `observability.py` | OpenTelemetry spans, metrics, and structured JSON logs | Scrubs `?apiKey=...` and secret headers before log emission |
| `cli.py` | Console entrypoint (`{{PROJECT_ID}}`) | Validates inputs fail-closed and exposes operational/serve commands |

---

## 3. Top Architectural Trade-Off Defenses

1. **Why Pydantic v2 `ConfigDict(extra="forbid", frozen=True)` instead of plain `dict` or permissive schemas?**
   - **Defense:** Eliminates schema drift, silent field injection, and mid-pipeline mutation bugs across agent boundaries. Rejecting unknown keys fail-closed stops prompt-injection payloads from smuggling unexpected parameters downstream.
2. **Why deterministic execution overwriting instead of letting the LLM generate CLI/API/IAM payloads directly?**
   - **Defense:** LLMs are probabilistic and vulnerable to subtle syntax hallucinations or privilege escalation (e.g., wildcard `"*"` permissions). Mapping `ActionType` Enum values to pure Python templates guarantees zero-hallucination execution.
3. **Why SQLite WAL MVCC + per-operation `FileLock` instead of a single global lock or immediate Managed Postgres?**
   - **Defense:** Fits cleanly inside the {{MAX_MEMORY_MB}}MB ceiling ({{DEPLOY_TARGET_LABEL}}) with zero external DB ops overhead. `PRAGMA journal_mode=WAL` allows concurrent non-blocking reads while `FileLock` serializes writes safely across async thread-pool workers.
4. **Why a 3-tier fallback cascade + {{MAX_MEMORY_MB}}MB RAM watchdog instead of retrying the primary LLM indefinitely?**
   - **Defense:** Any network timeout, 429/503, schema error, or memory spike cascades cleanly (Primary Gemini -> Secondary OpenRouter -> Tertiary Deterministic Heuristics), ensuring 100% evaluation availability and bounded memory.
5. **Why canonical JSON HMAC-SHA256 + `<=300s` TTL instead of standard `json.dumps()` or unsigned plan IDs?**
   - **Defense:** Default `json.dumps()` formatting varies by whitespace/key order and breaks signature verification. Canonical serialization (`sort_keys=True, separators=(',', ':'), ensure_ascii=False`) paired with `hmac.compare_digest()`, monotonic `plan_id` nonces, and `current_time >= expires_at` rejection prevents tampering and replay attacks.

---

## 4. 12 Principal AI Architect & Security Interview Q&As

> *Phase 12.5 Note: Customize metrics and domain examples below with actual shipped test counts, coverage %, and domain `ActionType` verbs before final release.*

1. **How do you prevent an LLM from hallucinating dangerous or out-of-scope actions?**
   - Every proposed action is validated against a strict `ActionType` `Literal` Enum allowlist. Any unallowlisted verb triggers fail-closed quarantine (`quarantined=True`, `INVALID_ACTION_ENUM_TYPE`), and execution payloads are overwritten deterministically in Python.
2. **How do you enforce Human-in-the-Loop (HITL) safety for high-risk operations?**
   - Actions are scored 1–5. Any action with Risk >= 3 without a validated mitigation and deterministic rollback is quarantined (`MISSING_MANDATORY_ROLLBACK`) and routed through traffic-light governance tiers before execution.
3. **How do you protect against prompt injection or Unicode homoglyph bypasses?**
   - All inbound text and identifiers undergo Unicode NFKC normalization (`unicodedata.normalize("NFKC", val).strip().casefold()`), strict Pydantic `extra="forbid"` validation, and `{{MCP_URI_PREFIX}}://` / path-traversal checks.
4. **How do you guarantee tamper-evident and replay-safe remediation plans?**
   - Plans are sealed with a SHA-256 `plan_digest` and HMAC-SHA256 `plan_signature` over canonical JSON, include a monotonic `plan_id` / `idempotency_key`, and enforce a `<=300s` TTL checked via `hmac.compare_digest()`.
5. **What happens if the primary LLM API goes down or returns malformed JSON?**
   - The `Reasoner` catches all transport, timeout, HTTP, JSON, and Pydantic validation errors and cascades to Secondary (OpenRouter, stripping `<think>...</think>` tags) and then Tertiary (offline Deterministic Heuristics).
6. **How do you prevent Denial-of-Service via oversized payloads within {{MAX_MEMORY_MB}}MB RAM?**
   - Dual-layer 10MB (10,485,760 bytes) defense: fast-path `Content-Length` header check plus a streaming chunk byte counter for chunked transfers, returning HTTP 413 / JSON-RPC `-32600` before heap buffering.
7. **How do you prevent OOM crashes during large reasoning turns?**
   - Output is capped at `maxOutputTokens={{MAX_OUTPUT_TOKENS}}`, and the RAM watchdog proactively cancels the active reasoning round and falls back if context/token buffers approach the {{MAX_MEMORY_MB}}MB ceiling.
8. **How do you avoid SQLite `database is locked` errors under async FastAPI concurrency?**
   - SQLite runs in WAL mode (`PRAGMA journal_mode=WAL;`), write operations are offloaded and serialized via per-operation `filelock.FileLock`, and reads use lock-free MVCC snapshots.
9. **How do you handle duplicate or retried mutation requests safely?**
   - Every mutation carries a unique `idempotency_key` / `plan_id`. The ledger checks for existing keys within the TTL window and returns the cached signed plan without re-executing state changes.
10. **How do you keep secrets out of logs and telemetry?**
    - `SensitiveQueryParamFilter` redacts `?apiKey=...` to `?apiKey=***` in access logs, structured JSON logging scrubs credential fields, and production startup fails closed if required secrets are missing.
11. **How do you ensure cross-platform reliability across Windows, macOS, Linux, and Docker?**
    - All file I/O, logging, and subprocess decoding explicitly pass `encoding="utf-8"` (avoiding Windows `cp1252` failures), and `pytest-timeout` prevents hanging async loops or locks in CI.
12. **How do you verify that documentation and architecture diagrams never drift from shipped code?**
    - Through the Release Cross-Document Sync Gate (Phase 12.5) and `AUDIT ONLY` forensic checks verifying `pyproject.toml` imports, `ActionType` Enum members, sequential Mermaid diagram numbering, and verbatim `ruff`/`mypy`/`pytest` receipts.

---

## 5. Cumulative Build Token & Cost Summary

> *Synced from `AUDIT_REMEDIATION_LOG.md` Section 3 during Phase 12.5.*

| Metric | Initial Estimate (Phase -1) | Final Cumulative Actual (Phase 12.5) | Variance |
|---|---|---|---|
| **Active Coding Model(s)** | *Populated in Phase -1* | *Synced in Phase 12.5* | — |
| **Total Input Tokens** | *Est. Input Tokens* | *Actual Input Tokens* | *TBD* |
| **Total Output Tokens** | *Est. Output Tokens* | *Actual Output Tokens* | *TBD* |
| **Total Build Cost (USD)** | *Est. Cost (USD)* | *Actual Cost (USD)* | *TBD* |
