# Executive Technical Interview & Screen-Share Guide (`INTERVIEW.md`)

> **Project:** Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`, `v1.0.0`)
> **Audience:** Principal AI Systems Architect, Staff Security Engineer, and Enterprise Engineering Leadership Interviews
> **Headline Proof:** `80` passing tests (`0` warnings), `93.57%` branch/line coverage, `< 500ms` deterministic policy validation, `2048MB` container ceiling, and `$0.49` total AI build cost (`57.4%` under `$1.15` estimate).

---

## 1. 60-Second Executive Opening Pitch (Word-for-Word Script)

> "Insurance claims teams want to automate routine claims adjudication, but naive LLM wrappers fail in three ways: they hallucinate payout math, miss policy exclusions, and leak policyholder PII into model logs.
>
> I built `veritas-claims-rag-mcp` (`v1.0.0`) to solve that with a **hybrid RAG + deterministic guardrail + dual-transport MCP architecture** that runs inside a strict `2048MB` container ceiling.
>
> On the retrieval side, instead of loading a heavy `500–900MB` PyTorch or Chroma stack, I combined **SQLite FTS5 BM25** with **`numpy` cosine similarity** in roughly `50MB` of RAM. Before any text hits an LLM, a deterministic **PII Redactor** masks SSNs, driver's licenses, bank routing numbers, and dates of birth, and wraps untrusted claim text in `<untrusted_telemetry_data>` delimiters.
>
> For reasoning, it runs a **3-tier resilience cascade**: Google Gemini (`gemini-3.8-flash-high`), OpenRouter (`qwen-2.5-coder-32b-instruct`), and offline **Deterministic Policy Rules**, protected by a `CostCircuitBreaker` and a `1750MB` RAM watchdog. Most importantly, the LLM **never** computes money or final notices—`GuardrailEngine` unconditionally overwrites the `execution_payload` using Python deductible/coinsurance math, scores it on a 4-tier Traffic-Light HITL matrix (`GREEN`, `YELLOW`, `RED`, `QUARANTINE`), and seals every decision in a SQLite WAL audit ledger with canonical JSON **HMAC-SHA256** and a `300`-second anti-replay TTL.
>
> The shipped `v1.0.0` release has **`80` passing tests**, **`93.57%` coverage**, **`< 500ms` deterministic validation**, and cost **`$0.49`** in total AI build tokens from architecture through adversarial red-teaming."

---

## 2. Step-by-Step Live Screen-Share Walkthrough (8–10 Minutes)

Follow this chronological tab-by-tab flow so the interviewer sees business value, architecture, code-level guardrails, transport security, and live execution in under 10 minutes.

### Minute 0–2: Architecture & 4-Tier HITL Governance (`README.md`)
- **Open:** `README.md` (Section `0`, `0a`, and `1f`).
- **What to show:**
  1. Walk through the three plain-English personas: **Claims Adjusters** (auto-approve routine claims `<= $2,500` in `< 500ms`), **SIU Fraud Auditors** (deterministic fraud referral triggers), and **Enterprise Gateways** (`stdio` JSON-RPC 2.0 + FastAPI `/v1/sse`).
  2. Scroll to **Diagram 1 (`1f`): Color-Coded 4-Tier HITL Governance**:
     - `GREEN` (`#1b5e20`, Risk 1): `APPROVE_STANDARD_PAYOUT` — only when `net_payout_usd <= 2500.00`, `citation_confidence >= 0.90`, `policy_active == True`, `missing_docs == False`, and verbatim `ClauseCitation` exists.
     - `YELLOW` (`#b26a00`, Risk 2): `REQUEST_SUPPORTING_DOCS` or `DENY_POLICY_EXCLUSION`.
     - `RED` (`#c62828`, Risk 3–4): `ESCALATE_ADJUSTER_REVIEW` (Risk 3) or `REFER_SIU_FRAUD_INVESTIGATION` (Risk 4), requiring human review and mandatory mitigations.
     - `QUARANTINE` (`#4a0007`, Risk 5): `QUARANTINE_CLAIM` — fail-closed quarantine on unlisted `ActionType`, prompt injection, or missing mandatory rollback/mitigation.

### Minute 2–4: Deterministic Guardrails & Payout Math (`guardrails/` & `models/enums.py`)
- **Open:** `src/veritas_claims_rag_mcp/models/enums.py`, `src/veritas_claims_rag_mcp/guardrails/payout_calculator.py`, and `src/veritas_claims_rag_mcp/guardrails/quarantine.py`.
- **What to show:**
  1. In `models/enums.py`, point to `ActionType` (`Literal[...]` + `VALID_ACTION_TYPES` frozenset) and `TIER_COLORS` mapping 1:1 to the Mermaid diagram.
  2. In `guardrails/payout_calculator.py`, show `calculate_payout()`:
     - Explicit `math.isfinite(...)` guard (rejects `NaN`/`Inf` floats) and non-negative / `(0.0, 1.0]` `coinsurance_pct` validation.
     - Exact deterministic formula: `max(0.0, round((min(claimed_amount_usd, coverage_limit_usd) - deductible_usd) * coinsurance_pct, 2))`.
  3. In `guardrails/quarantine.py`, show `GuardrailEngine.enforce()`:
     - Immediately discards any `llm_execution_payload` (`_ = llm_execution_payload`).
     - Rejects unlisted actions (`INVALID_ACTION_ENUM_TYPE`), rejects Risk `>= 3` without mitigations (`MISSING_MANDATORY_ROLLBACK`), downgrades `APPROVE_STANDARD_PAYOUT` if ceiling/citation/preconditions fail, and unconditionally overwrites `ExecutionPayload` with deterministic `payout_calculation`, `adjudication_notice`, `pii_redaction_summary`, `clause_citations`, and `rollback`.

### Minute 4–6: PII Redaction, Hybrid RAG & 3-Tier Resilience (`rag/` & `reasoner/resilience.py`)
- **Open:** `src/veritas_claims_rag_mcp/rag/pii_redactor.py`, `src/veritas_claims_rag_mcp/rag/retriever.py`, and `src/veritas_claims_rag_mcp/reasoner/resilience.py`.
- **What to show:**
  1. In `rag/pii_redactor.py`, show `redact_pii()` and `redact_claim_intake()` masking SSN (`[REDACTED_SSN]`), driver's license (`[REDACTED_DL]`), bank routing (`[REDACTED_ROUTING]`), and DOB (`[REDACTED_DOB]`) before LLM inference or ledger persistence.
  2. In `rag/retriever.py`, highlight why we chose **SQLite FTS5 BM25 + `numpy` cosine similarity** (~`50MB` RAM) over PyTorch/Chroma (`500–900MB` RAM), plus Unicode NFKC normalization.
  3. In `reasoner/resilience.py`, show `ResilientReasoner`, `CostCircuitBreaker` (`MAX_SESSION_TOKEN_BUDGET = 500_000`, `DAILY_API_COST_LIMIT_USD = 10.00`), `check_ram_watchdog()` (`1750.0` MB threshold), and `retry_with_backoff` (3 full-jitter attempts on HTTP `429`/`503`) cascading from Gemini -> OpenRouter -> offline `HeuristicsEngine`.

### Minute 6–8: Dual-Transport MCP, Streaming 10MB Defense & SQLite WAL (`mcp/` & `ledger/store.py`)
- **Open:** `src/veritas_claims_rag_mcp/mcp/server_stdio.py`, `src/veritas_claims_rag_mcp/mcp/server_sse.py`, and `src/veritas_claims_rag_mcp/ledger/store.py`.
- **What to show:**
  1. In `mcp/server_stdio.py`, show UTF-8 line-buffered JSON-RPC 2.0 framing, `sys.stderr` logging (keeping `stdout` clean for protocol frames), and full `tools/*`, `prompts/*`, `resources/*` under `veritas://`.
  2. In `mcp/server_sse.py`, show the pure ASGI `MaxBodySizeMiddleware` (fast-path `Content-Length` check including negative-header rejection + streaming chunk byte counter aborting `Transfer-Encoding: chunked` at `10,485,760` bytes with HTTP `413`), `hmac.compare_digest()` auth, `SensitiveQueryParamFilter` (`?apiKey=***`), `asyncio.to_thread()` offloading, and lifespan `SIGTERM`/`SIGINT` `wal_checkpoint_truncate()`.
  3. In `ledger/store.py`, show `canonical_plan_json()` (`sort_keys=True, separators=(",", ":"), ensure_ascii=False`), `sign_plan()`, `verify_plan_signature()` (`<= 300s` TTL + `hmac.compare_digest()`), lock-free MVCC reads, and per-operation `filelock.FileLock` writes.

### Minute 8–10: Live Terminal Demo + CI/CD & Multi-Cloud Proof
Run these **2 copy-pasteable Windows PowerShell commands** live on screen to demonstrate both a zero-side-effect dry-run and a cryptographically signed SQLite WAL + JSONL audit run:

```powershell
# 1. Create a sample claim fixture and run a deterministic dry-run (< 500ms, no DB writes)
@'
{"claim_id":"CLM-LIVE-001","policy":{"policy_id":"POL-AUTO-1001","policy_type":"auto","policy_active":true,"coverage_limit_usd":25000.0,"deductible_usd":500.0,"coinsurance_pct":1.0,"days_since_policy_inception":365,"exclusions":[]},"claimed_amount_usd":1200.0,"incident_description":"Rear bumper collision in grocery parking lot.","missing_docs":false,"missing_doc_types":[],"anomaly_indicator_count":0,"duplicate_claim_within_days":null,"evidence":[{"evidence_id":"EV-LIVE-001","document_type":"police_report","redacted_text":"Low-speed rear collision documented at scene.","pii_redacted_count":0,"citations":[{"clause_id":"AUTO-COL-4.1","section":"Collision Coverage","verbatim_text":"Collision coverage pays actual cash value up to limit minus deductible.","confidence":0.95}]}]}
'@ | Set-Content -Path tmp_claim_live.json -Encoding utf8
veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_live.json --dry-run
```

```powershell
# 2. Run a live audited adjudication (seals HMAC-SHA256 plan to SQLite WAL + audit_logs/) and clean up fixture
$env:PLAN_SIGNING_SECRET = "local-demo-secret"
veritas-claims-rag-mcp adjudicate --claim-file tmp_claim_live.json
Remove-Item tmp_claim_live.json -ErrorAction SilentlyContinue
```

- **Close the walkthrough** by briefly opening:
  - `.github/workflows/ci.yml` — Python `3.13` blocking + `3.14` non-blocking matrix, `uv.lock` frozen sync, `ruff`, `mypy`, `pytest --cov-fail-under=90`, `pip-audit`, PEP 639 license gate, and scoped secret scan.
  - `deploy/` — turnkey `veritas-claims-rag-mcp-deploy.sh`, `aws-ecs-task-definition.json` (AWS ECS Fargate), `azure-container-app.yaml` (Azure Container Apps), `gcp-cloud-run.yaml` (Google Cloud Run), and `serverless-container.yaml` (Knative).

---

## 3. 18 Principal AI Architect & Security Interview Q&As

### 1. Why Hybrid RAG (`SQLite FTS5 + numpy`) instead of Pinecone or Chroma/PyTorch?
**Answer:** Our container memory ceiling is `2048MB`, and PyTorch + local embedding models or Chroma typically consume `500–900MB` of RSS before handling a single request. By pairing SQLite FTS5 (BM25 lexical search for exact policy clause IDs and exclusion terms) with lightweight `numpy` cosine similarity in `rag/retriever.py`, our entire RAG footprint stays around `~50MB` of RAM with zero external vector-DB network latency or SaaS vendor lock-in.

### 2. How do you guarantee the LLM never calculates a wrong payout or ignores a deductible?
**Answer:** The LLM never owns the math. In `guardrails/quarantine.py`, `GuardrailEngine.enforce()` explicitly discards any `llm_execution_payload` (`_ = llm_execution_payload`) and unconditionally overwrites `execution_payload["payout_calculation"]` using `calculate_payout()` in `guardrails/payout_calculator.py` (`max(0.0, (min(claimed, limit) - deductible) * coinsurance_pct)`). Even if an LLM hallucinates a `$50,000` payout on a `$1,200` claim, the deterministic Python layer overwrites it to `$700.00` before signing.

### 3. How do you prevent hallucinations in policy citations (`ClauseCitation` gate)?
**Answer:** Every `APPROVE_STANDARD_PAYOUT` decision requires both `citation_confidence >= 0.90` and at least one non-empty `ClauseCitation` object (`clause_id`, `section`, `verbatim_text`, `confidence`) extracted from the retrieved evidence. In `GuardrailEngine.enforce()`, if `not all_citations` or confidence is below `0.90`, the engine automatically blocks auto-approval and escalates to `ESCALATE_ADJUSTER_REVIEW` (or `QUARANTINE_CLAIM` if mitigations are absent).

### 4. Walk me through your 4-tier Traffic-Light HITL governance (`GREEN`, `YELLOW`, `RED`, `QUARANTINE`).
**Answer:** Every adjudication maps to a `1–5` risk score and a color-coded tier defined in `models/enums.py` and `guardrails/risk_scorer.py`:
- **`GREEN` (`#1b5e20`, Risk 1):** `APPROVE_STANDARD_PAYOUT` — `net_payout_usd <= 2500.00`, `citation_confidence >= 0.90`, active policy, complete docs, verbatim citation.
- **`YELLOW` (`#b26a00`, Risk 2):** `REQUEST_SUPPORTING_DOCS` or `DENY_POLICY_EXCLUSION` — deterministic documentation hold or verbatim exclusion denial.
- **`RED` (`#c62828`, Risk 3–4):** `ESCALATE_ADJUSTER_REVIEW` (Risk 3) or `REFER_SIU_FRAUD_INVESTIGATION` (Risk 4) — requires human adjuster/SIU sign-off and mandatory mitigations.
- **`QUARANTINE` (`#4a0007`, Risk 5):** `QUARANTINE_CLAIM` — fail-closed state whenever an unlisted `ActionType`, prompt injection, or missing Risk `>= 3` rollback/mitigation is detected.

### 5. How do you detect and escalate SIU fraud deterministically (`fraud_rules.py`)?
**Answer:** In `heuristics/fraud_rules.py`, `evaluate_fraud_rules()` runs three deterministic checks before any auto-approval is considered: (1) `anomaly_indicator_count >= 2`, (2) `duplicate_claim_within_days <= 30`, or (3) `days_since_policy_inception <= 14`. Tripping any rule deterministically routes the claim to `REFER_SIU_FRAUD_INVESTIGATION` (Risk 4, `RED`).

### 6. How do you protect policyholder PII (`SSN`, `DL`, bank routing, `DOB`) end-to-end?
**Answer:** `rag/pii_redactor.py` runs `redact_pii()` and `redact_claim_intake()` at intake—before prompt compilation, LLM inference, or audit logging. It masks SSNs (`[REDACTED_SSN]`), driver's licenses (`[REDACTED_DL]`), ABA routing numbers (`[REDACTED_ROUTING]`), and dates of birth (`[REDACTED_DOB]`), while `GuardrailEngine` also redacts the generated rationale and records only aggregate `pii_redacted_count` metrics in `ExecutionPayload`.

### 7. What happens if Gemini goes down, hits HTTP 429/503, or returns malformed JSON?
**Answer:** `ResilientReasoner` in `reasoner/resilience.py` implements a **total exception cascade**. Primary Gemini (`gemini-3.8-flash-high` with `thinkingBudget=2048` and `maxOutputTokens=8192`) retries `429`/`503` up to 3 times with full-jitter exponential backoff. Any failure—timeout, HTTP error, JSON/Pydantic validation error, Protobuf schema error, or empty output—cascades to Secondary OpenRouter (`qwen-2.5-coder-32b-instruct`, which strips `<think>...</think>` blocks). If Secondary also fails, it cascades cleanly to Tertiary `HeuristicsEngine` (`$0.00` offline rules) for 100% uptime.

### 8. How do you prevent runaway AI token bills or container OOM crashes (`CostCircuitBreaker` + `1750MB` RAM watchdog)?
**Answer:** `CostCircuitBreaker` tracks cumulative session tokens (`MAX_SESSION_TOKEN_BUDGET = 500_000`) and daily spend (`DAILY_API_COST_LIMIT_USD = 10.00`); once tripped, it immediately bypasses paid LLM APIs and routes to offline `HeuristicsEngine`. Alongside that, `check_ram_watchdog()` checks process RSS (`WorkingSetSize` on Windows, `/proc/self/status` `VmRSS` on Linux) against a `1750.0` MB threshold (`~85%` of the `2048MB` container ceiling) and raises `MemoryWatchdogError`, triggering an immediate fallback to offline rules before the kernel OOM-killer can terminate the pod.

### 9. Why build both `stdio` and SSE transports for MCP, and how did you secure them?
**Answer:** Local IDE/desktop MCP hosts (like Claude Desktop or local CLI agents) use `stdio` JSON-RPC 2.0, while enterprise gateways and cloud containers use HTTP/SSE (`/v1/sse`). Both share the exact same `handle_jsonrpc_line()` core in `mcp/server_stdio.py`. On `stdio`, logs go strictly to `sys.stderr` with UTF-8 line buffering so `stdout` stays clean. On HTTP/SSE (`mcp/server_sse.py`), every request authenticates against `MCP_API_KEY` (`Bearer`, `X-API-Key`, or `?apiKey=`) using constant-time `hmac.compare_digest()`, fails closed in production if unconfigured, and attaches `SensitiveQueryParamFilter` to `uvicorn.access` so `?apiKey=...` is masked to `?apiKey=***` in logs.

### 10. How do you prevent chunked-transfer DoS attacks (`MaxBodySizeMiddleware` 10MB cap)?
**Answer:** Checking only `Content-Length` is easily bypassed by `Transfer-Encoding: chunked` streams. `MaxBodySizeMiddleware` in `mcp/server_sse.py` is a pure ASGI middleware with two layers: (1) a fast-path `Content-Length` check that rejects negative values (`400`) or payloads `> 10,485,760` bytes (`413`), and (2) a `limited_receive()` wrapper that counts cumulative streamed chunk bytes in real time and aborts the request with HTTP `413` the moment it crosses `10MB`, before buffering into heap.

### 11. How do you prevent SQLite lock contention or writer starvation under concurrent SSE traffic?
**Answer:** `AuditLedgerStore` in `ledger/store.py` enables `PRAGMA journal_mode=WAL;` so readers never block writers and writers never block readers. All read queries (`list_events`, `get_plan`) use **lock-free MVCC reads** without acquiring `filelock`. Write operations instantiate a per-operation `filelock.FileLock` (`{db_path}.lock`) to serialize writers safely across processes, and FastAPI offloads blocking SQLite/JSON-RPC work off the event loop via `asyncio.to_thread()`.

### 12. How do you prove an adjudication decision wasn't tampered with or replayed?
**Answer:** Every `AdjudicationPlan` is serialized via `canonical_plan_json()` (`sort_keys=True, separators=(",", ":"), ensure_ascii=False`), hashed into `plan_digest` (SHA-256), and signed into `plan_signature` (HMAC-SHA256). Each plan embeds `issued_at`, `expires_at` (`<= 300` seconds TTL), and a unique `plan_id` / `idempotency_key`. `verify_plan_signature()` rejects expired plans and compares digests/signatures with `hmac.compare_digest()`, while `AuditLedgerStore` deduplicates replayed `plan_id`s idempotently.

### 13. How do you block prompt injection and Unicode homoglyph bypasses?
**Answer:** In `reasoner/prompt_compiler.py`, `wrap_untrusted_telemetry()` neutralizes case-insensitive `</untrusted_telemetry_data>` tags inside claim text before wrapping it in `<untrusted_telemetry_data>` XML delimiters. In `heuristics/exclusion_rules.py`, `normalize_nfkc()` applies Unicode NFKC normalization and casefolding so full-width or homoglyph characters (e.g., `ｆｌｏｏｄ`) normalize to `flood` and cannot evade exclusion matching. Even if an attacker tricks the LLM into emitting a bogus action, `GuardrailEngine` quarantines any unlisted `ActionType`.

### 14. What did your Phase 12 adversarial red-team audit catch (`ADV-001` through `ADV-005`)?
**Answer:** Our cross-model red-team audit (`tests/test_phase12_adversarial.py`) caught and fixed five subtle edge cases:
- **`ADV-001`:** `float("inf")` and `NaN` monetary inputs bypassed `>= 0` checks—fixed with `math.isfinite()` in `models/claims.py` and `payout_calculator.py`.
- **`ADV-002`:** Hyphenated/punctuated phrases in narratives bypassed partial exclusion ambiguity—fixed with regex tokenization (`[a-z0-9]+`) in `exclusion_rules.py`.
- **`ADV-003`:** Circular `$ref` schemas in `clean_gemini_schema()` risked infinite recursion—fixed with a `visited_refs` cycle guard and description preservation.
- **`ADV-004`:** Shutdown `wal_checkpoint_truncate()` lacked `FileLock` coordination—fixed by acquiring the ledger `FileLock` during lifespan shutdown.
- **`ADV-005`:** Negative `Content-Length` headers could slip past `> 10MB` checks—fixed by rejecting `content_length < 0` with HTTP `400`.

### 15. How do you test AI reasoning deterministically in CI/CD without burning API credits?
**Answer:** `evals/golden_cases.json` (`EVAL-001` through `EVAL-005`) paired with `tests/test_golden_evals.py` tests every Traffic-Light tier, payout floor, exclusion rule, SIU trigger, and quarantine path against the offline Tertiary `HeuristicsEngine` and `GuardrailEngine`. For Primary/Secondary client tests (`tests/test_reasoner.py`), we mock only the external `httpx` network boundary so the full 80-test suite runs in `~2.7s` at `$0.00` API cost.

### 16. How did you handle supply-chain security in GitHub Actions?
**Answer:** `.github/workflows/ci.yml` enforces frozen `uv.lock` installs (`uv sync --frozen --extra dev`), `ruff check` + `ruff format --check`, strict `mypy src tests`, `pytest --cov-fail-under=90` with a `15s` thread timeout, `pip-audit` vulnerability scanning, a PEP 639-aware `importlib.metadata` permissive license gate, and a scoped secret scan. Python `3.13` is blocking while `3.14` runs as a forward-compatibility matrix job.

### 17. How do you deploy a SQLite WAL service safely to serverless/container runtimes?
**Answer:** Both `Dockerfile` and `Dockerfile.serverless` run as non-root `sentinel:sentinel` (`UID 10001`) with `read_only: true` root filesystems, `2048m` memory caps, and writable mounts only for `/app/data` and `/app/audit_logs`. During graceful shutdown (`SIGTERM`/`SIGINT`), `server_sse.py` drains active SSE streams and runs `PRAGMA wal_checkpoint(TRUNCATE)` under `FileLock` so `-wal` frames flush cleanly into the main `.db` file before container termination. All cloud manifests live in `deploy/` for AWS ECS Fargate, Azure Container Apps, Google Cloud Run, and Knative.

### 18. How does your 19+ years of enterprise integration & high-availability background shape this AI architecture?
**Answer:** Two decades of building mission-critical enterprise systems taught me to treat LLMs as **untrusted, non-deterministic external dependencies**, not systems of record. That's why every enterprise boundary in `veritas-claims-rag-mcp`—canonical serialization, HMAC-SHA256 anti-replay, `idempotency_key` deduplication, WAL MVCC concurrency, bounded memory/body ceilings, graceful `SIGTERM` checkpointing, and deterministic circuit-breaker fallbacks—is engineered first, with the LLM plugged cleanly inside those guardrails.

---

## 4. Pre-Call Screen-Share Quick Checklist

1. **Open Editor Tabs in Presentation Order:** `README.md` -> `models/enums.py` -> `guardrails/payout_calculator.py` -> `guardrails/quarantine.py` -> `rag/pii_redactor.py` -> `rag/retriever.py` -> `reasoner/resilience.py` -> `mcp/server_sse.py` -> `ledger/store.py` -> `.github/workflows/ci.yml`.
2. **Zoom Editor Font to `130%`:** Collapse sidebars/minimap if needed so code and Mermaid diagrams are crisp over video compression.
3. **Second Monitor / Reference Setup:** Keep `INTERVIEW.md` and `CHEATSHEET.md` open on your secondary display for instant metric and Q&A recall.
4. **Verify Virtualenv & CLI Before Joining:** Run `.venv\Scripts\Activate.ps1` and `veritas-claims-rag-mcp --version` in your terminal so there is zero setup lag during Minute 8–10.
5. **Confirm Clean Workspace:** Run `git status --short` to ensure no stray `tmp_*.json` fixtures or test artifacts are left in the root before sharing your screen.
