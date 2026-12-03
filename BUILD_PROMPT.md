# Master Build Prompt Chain (`BUILD_PROMPT.md`) — `veritas-claims-rag-mcp` (`v1.0.0`)

> **Purpose:** Complete, copy-pasteable **Phase -1 through Phase 12** prompt chain used to architect, build, harden, verify, and release **Veritas Claims RAG MCP (`veritas-claims-rag-mcp`, `v1.0.0`)** under the Enterprise AI Agent Blueprint `v1.4.0` standard.
>
> **Master Cross-Links:**
> - **PromptOps & Operational Modes Registry:** [`modular_prompt.md`](modular_prompt.md) (Refiner, Guided Autopilot, `AUDIT ONLY`, `CR-GUARD`, Runtime `prompts/modules/`, Red-Team)
> - **12-Phase Engineering Roadmap & DoD:** [`Enterprise_Blueprint.md`](Enterprise_Blueprint.md)
> - **Chronological Ledger & FinOps Token/Cost Budget:** [`AUDIT_REMEDIATION_LOG.md`](AUDIT_REMEDIATION_LOG.md)
> - **Master Governance Handbook:** [`GEMINI.md`](GEMINI.md) | **Compact Index:** [`PROJECT_MAP.md`](PROJECT_MAP.md) | **Release Summary:** [`CHANGELOG.md`](CHANGELOG.md)

---

## How to Use This Prompt Chain

1. **Sequential Fresh-Session Execution:** Paste one phase prompt per fresh AI coding session (1–2 phases max per session, ~60% context ceiling) using the Guided Autopilot protocol in [`modular_prompt.md` Section 2](modular_prompt.md#2-step-by-step-guided-autopilot-progression-execute-phase-n).
2. **Pre-Flight & Verification Discipline:** Every build phase enforces the **4-Line Pre-Flight Invariant Echo**, explicit `encoding="utf-8"` file I/O, Pydantic v2 `ConfigDict(extra="forbid", frozen=True)`, `>= 90%` test coverage (`0` warnings), and updates to [`AUDIT_REMEDIATION_LOG.md`](AUDIT_REMEDIATION_LOG.md) and [`PROJECT_MAP.md`](PROJECT_MAP.md).
3. **Finalized `v1.0.0` Build Receipts:**
   - **Verification Gate:** `80 passed` (`93.57%` coverage), `0` `ruff` lint/format issues, `0` `mypy` errors across `50` source files.
   - **Build FinOps Total ([`AUDIT_REMEDIATION_LOG.md` Section 3](AUDIT_REMEDIATION_LOG.md#3-build-token--cost-finops-ledger)):** `$0.49` actual USD vs. `$1.15` initial estimate (`631,900` input / `124,000` output tokens on Gemini 4 Hydrogen Medium at `$0.30 / $2.50` per 1M tokens).

---

## Pre-Build & Operational Modes (Cross-Linked to `modular_prompt.md`)

| Mode | Trigger Phrase | Registry Reference |
|---|---|---|
| **Prompt Refiner** (Pre-Phase -1) | `Refine Prompt: <plain English idea>` | [`modular_prompt.md` Section 1](modular_prompt.md#1-human-to-architect-prompt-refiner-refine-prompt-plain-english-idea) |
| **Guided Autopilot** (Phases 0–12) | `Execute Phase <N>` | [`modular_prompt.md` Section 2](modular_prompt.md#2-step-by-step-guided-autopilot-progression-execute-phase-n) |
| **Read-Only Forensic Audit** | `Run Read-Only Forensic Audit` / `AUDIT ONLY` | [`modular_prompt.md` Section 3](modular_prompt.md#3-on-demand-read-only-forensic-audit-run-read-only-forensic-audit--audit-only-mode) (outputs to [`Forensics.md`](Forensics.md)) |
| **Mid-Build Change Control** | `Change Request: <requirement>` / `CR-GUARD` | [`modular_prompt.md` Section 4](modular_prompt.md#4-mid-build-change-request--retrofit-guardrail-change-request-requirement--cr-guard) |

---

## Phase -1: Hard-Gated Interactive Architect PLAN Mode & Domain Bootstrapper

> **Spec:** [`GEMINI.md` Phase -1](GEMINI.md) | [`docs/BUSINESS_BRIEF.md`](docs/BUSINESS_BRIEF.md) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.02` / Actual `$0.01` (`18,500` In / `2,400` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase -1 (Interactive Architect PLAN Mode & Domain Bootstrapper) for `veritas-claims-rag-mcp`.

1. Inspect `docs/BUSINESS_BRIEF.md` and `GEMINI.md` (`[PROJECT_CONFIGURATION]`). Do NOT modify `GEMINI.md`, `Enterprise_Blueprint.md`, or create `src/` code until you output all 5 artifacts below and receive explicit `"APPROVED"` confirmation:
   - **Artifact 1 — Requirement Gap Analysis & 3–5 Clarifying Questions:** Extract goals, PII sensitivity (SSN, driver's license, bank routing, DOB), `$2,500.00` auto-approval ceiling, `>= 0.90` citation confidence, `< 500ms` deterministic latency, offline fallback, and `2048MB` RAM cap.
   - **Artifact 2 — Active Coding Model & Pricing Confirmation:** Confirm the active coding model (Gemini 4 Hydrogen Medium) and per-1M token rates (`$0.30` In / `$2.50` Out, labeled `[User-Confirmed Rate]` or `[Estimated Planning Rate]`).
   - **Artifact 3 — Tech Stack & Trade-Off Matrix with Devil's Advocate Pushback:** Compare SQLite FTS5 + lightweight `numpy` dense cosine similarity (`~50MB` RAM, zero external SaaS) vs. `pgvector` vs. FAISS/Chroma; compare SQLite WAL + `FileLock` vs. managed Postgres; push back on any choice breaching `2048MB` RAM.
   - **Artifact 4 — Upfront Build Token & Cost Budget Table:** Seed `AUDIT_REMEDIATION_LOG.md` Section 3 (`Phase -1` through `Phase 12`).
   - **Artifact 5 — Proposed Domain Contract Preview & HALT:** Present the canonical `ActionType` Literal Enum (`APPROVE_STANDARD_PAYOUT`, `REQUEST_SUPPORTING_DOCS`, `ESCALATE_ADJUSTER_REVIEW`, `REFER_SIU_FRAUD_INVESTIGATION`, `DENY_POLICY_EXCLUSION`, `QUARANTINE_CLAIM`), deterministic payout formula `max(0.0, (min(claimed_amount_usd, coverage_limit_usd) - deductible_usd) * coinsurance_pct)`, and `veritas://` MCP URI prefix.
2. **HALT** and wait for `"APPROVED"`. Upon `"APPROVED"`, replace all `[DOMAIN REFERENCE]` FinOps placeholders in `GEMINI.md` and `Enterprise_Blueprint.md` with Veritas Claims invariants (zero residual AWS EC2/S3/RDS/EBS/EIP references).
~~~

---

## Phase 0: Requirements, Architecture & Navigation Hub

> **Spec:** [`Enterprise_Blueprint.md` Phase 0 (L32–L60)](Enterprise_Blueprint.md#L32-L60) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.08` / Actual `$0.04` (`42,000` In / `9,800` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 0 (`0.1`–`0.9`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `docs/BUSINESS_BRIEF.md`, `GEMINI.md`, and `Enterprise_Blueprint.md` lines 32–60.
2. **Deliverables (explicit `encoding="utf-8"` on all writes):**
   - `Blueprint_Repo_Baseline_AuditReport.md`: 10-dimension baseline forensic audit with letter grades and technical debt backlog.
   - `docs/PRD.md` (personas, FS-1 to FS-8, KPIs), `docs/TRD.md` (Pydantic v2 contracts, payout/SIU formulas, Gemini `thinkingBudget=2048`, `8192` token cap, `10MB` ceiling), `docs/URD.md` (adjuster, SIU auditor, gateway workflows), and `docs/ARCHITECTURE.md` (sequential `0., 1., 2., 3...` Mermaid C4, 4-tier HITL, SQLite MVCC diagrams).
   - `README.md` (from `README_TEMPLATE.md`, including Section `1f` 4-tier Traffic-Light HITL graph with semantic hex harmony `GREEN=#1b5e20`, `YELLOW=#b26a00`, `RED=#c62828`, `QUARANTINE=#4a0007`) and `CHEATSHEET.md` (45s hook, module table, 12 Q&As).
   - `Blueprint_Debug_Log.md` (incident/loophole registry) and compact (< 60-line) `PROJECT_MAP.md`.
3. **Verification:** Verify zero residual AWS FinOps references, zero `"TBD"`/`"Planned"` stubs, valid relative Markdown links, and clean `git status --short`.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` Sections 2 & 3 and emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 1`.
~~~

---

## Phase 1: Foundation, Packaging & Environment Security

> **Spec:** [`Enterprise_Blueprint.md` Phase 1 (L64–L72)](Enterprise_Blueprint.md#L64-L72) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.06` / Actual `$0.02` (`28,400` In / `4,200` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 1 (`1.1`–`1.6`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 64–72. Emit the 4-Line Pre-Flight Invariant Echo before editing code.
2. **TDD & Foundation Deliverables:**
   - `pyproject.toml`: PEP 517/621 targeting Python `3.13+`, `veritas-claims-rag-mcp` console script, `pytest-timeout` (`timeout = 15`, `timeout_method = "thread"`), `asyncio_mode = "auto"`, `ruff`, `mypy`, `numpy`, `pypdf`, `pydantic>=2`, `fastapi`, `uvicorn`, `filelock`, `click`, `httpx`, `opentelemetry-api`, `opentelemetry-sdk`.
   - `.env.example` (no real secrets; includes `GEMINI_MODEL_NAME`, `PLAN_SIGNING_SECRET`, `MCP_API_KEY`, `VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET`, `FILELOCK_TIMEOUT_SEC`, etc.) and `.gitignore` (verify `git check-ignore -v .env`).
   - Purge stray scaffolding, finalize `GEMINI.md`, scaffold `src/veritas_claims_rag_mcp/cli.py` and `tests/test_phase1_foundation.py`.
   - Run `pip install -e ".[dev]"` and generate deterministic `uv.lock`.
3. **Verification:** Run `ruff check src/ tests/ && mypy src/ tests/ && pytest -q --cov=src/veritas_claims_rag_mcp` (`>= 90%` coverage).
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 2`.
~~~

---

## Phase 2: Modular Core Architecture & Contract Isolation

> **Spec:** [`Enterprise_Blueprint.md` Phase 2 (L76–L90)](Enterprise_Blueprint.md#L76-L90) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.09` / Actual `$0.07` (`92,000` In / `18,500` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 2 (`2.1`–`2.3`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 76–90. Emit the 4-Line Pre-Flight Invariant Echo.
2. **TDD Package Decomposition under `src/veritas_claims_rag_mcp/`:**
   - `config.py`: `pydantic-settings` with `GEMINI_MODEL_NAME="gemini-3.8-flash-high"`, `MAX_OUTPUT_TOKENS=8192`, `MAX_PAYLOAD_SIZE_BYTES=10485760`, `FILELOCK_TIMEOUT_SEC=10.0`, fail-closed production secret checks.
   - `models/` (`enums.py`, `claims.py`, `adjudication.py`, `audit.py`): `ConfigDict(extra="forbid", frozen=True)`, canonical `ActionType` Enum, `coinsurance_pct` default `1.0`, ISO-8601 UTC `issued_at`/`expires_at` (`<= 300s` TTL), `plan_id` nonce.
   - `rag/` (`ingestor.py`, `retriever.py`, `pii_redactor.py`), `guardrails/` (`risk_scorer.py`, `quarantine.py`, `payout_calculator.py`, `rollback.py`), `heuristics/` (`coverage_rules.py`, `exclusion_rules.py`, `fraud_rules.py`, `engine.py`), `reasoner/` (`client.py`, `openrouter.py`, `prompt_compiler.py`), `ledger/` (`store.py`), `mcp/` (`server_stdio.py`, `server_sse.py`), `cli.py`, and `__init__.py` compatibility shims.
   - Author baseline contract/import unit tests in `tests/test_phase2_*.py`.
3. **Verification:** Run `ruff check src/ tests/ && ruff format --check src/ tests/ && mypy src/ tests/ && pytest -q --cov=src/veritas_claims_rag_mcp --cov-fail-under=90`.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 3`.
~~~

---

## Phase 3: Gemini 3.8 Flash High Reasoner & Multi-Model Resilience

> **Spec:** [`Enterprise_Blueprint.md` Phase 3 (L94–L105)](Enterprise_Blueprint.md#L94-L105) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.11` / Actual `$0.05` (`68,000` In / `11,500` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 3 (`3.1`–`3.9`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 94–105. Emit the 4-Line Pre-Flight Invariant Echo.
2. **TDD Implementation:**
   - `reasoner/resilience.py`: Implement `CostCircuitBreaker` (`MAX_SESSION_TOKEN_BUDGET=500_000`, `DAILY_API_COST_LIMIT_USD=10.00`), `check_ram_watchdog` (`1750MB` threshold inside `2048MB` cap), `retry_with_backoff` (3 attempts, 1.0s–8.0s full jitter on HTTP 429/503), and `ResilientReasoner` total exception cascade (`Primary Gemini -> Secondary OpenRouter -> Tertiary Deterministic Heuristics`).
   - `reasoner/client.py`: Dynamic `GEMINI_MODEL_NAME`, `thinkingConfig.thinkingBudget=2048`, `maxOutputTokens=8192`, bound `responseSchema`.
   - `reasoner/prompt_compiler.py`: `clean_gemini_schema()` (resolve `$defs`, strip `$schema`/`additionalProperties`, collapse `anyOf` nullables, filter via `ALLOWED_GEMINI_FIELDS`, exclude `execution_payload`), `< 4,000`-token context compaction, bounded `800L/46KB` reads, `<untrusted_telemetry_data>` isolation.
   - `reasoner/openrouter.py`: Strip `<think>...</think>` blocks and markdown fences before JSON parsing.
   - Synchronize `prompts/modules/*.md` with [`modular_prompt.md` Section 5](modular_prompt.md#5-runtime-application-prompt-modules-synchronized-with-promptsmodules) and add `tests/test_reasoner.py`.
3. **Verification:** Run `ruff check`, `ruff format --check`, `mypy`, and `pytest -q --cov=src/veritas_claims_rag_mcp --cov-fail-under=90`.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 4`.
~~~

---

## Phase 4: Deterministic Claims Heuristics & Guardrail Expansion

> **Spec:** [`Enterprise_Blueprint.md` Phase 4 (L109–L126)](Enterprise_Blueprint.md#L109-L126) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.12` / Actual `$0.05` (`72,000` In / `12,000` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 4 (`4.1`–`4.9`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 109–126. Emit the 4-Line Pre-Flight Invariant Echo.
2. **TDD Implementation:**
   - `heuristics/`: Unicode NFKC normalization (`unicodedata.normalize("NFKC", val).strip().casefold()`) and deterministic rules for `APPROVE_STANDARD_PAYOUT` (`<= $2,500`, `citation_confidence >= 0.90`, `policy_active`, no `missing_docs`), `REQUEST_SUPPORTING_DOCS`, `DENY_POLICY_EXCLUSION`, `ESCALATE_ADJUSTER_REVIEW`, and `REFER_SIU_FRAUD_INVESTIGATION` (`anomaly_indicator_count >= 2`, duplicate hash `<= 30` days, inception `<= 14` days).
   - `config/policy_mappings.json` & `guardrails/catalog.py`: Raise `CatalogNotFoundError` when missing/corrupted and route to Tertiary engine (no silent `$0.0` defaults).
   - `rag/pii_redactor.py` & `rag/retriever.py`: Redact SSN, driver's license, bank routing, and DOB before inference/logging; hybrid FTS5 + `numpy` cosine search.
   - `guardrails/quarantine.py` & `payout_calculator.py`: Unconditionally overwrite `execution_payload` (`payout_calculation`, `adjudication_notice`, `pii_redaction_summary`, `clause_citations`, `rollback`), enforce `QUARANTINE_CLAIM` on invalid Enum or Risk `>= 3` missing rollback, and enforce canonical JSON HMAC-SHA256 signing + `<= 300s` anti-replay + `plan_id` idempotency + `--dry-run`.
   - Add `tests/test_phase4_guardrails_rag.py`.
3. **Verification:** Run `ruff`, `mypy`, and `pytest -q --cov=src/veritas_claims_rag_mcp --cov-fail-under=90`.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 5`.
~~~

---

## Phase 5: Dual-Transport Model Context Protocol (MCP) Expansion

> **Spec:** [`Enterprise_Blueprint.md` Phase 5 (L130–L150)](Enterprise_Blueprint.md#L130-L150) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.10` / Actual `$0.04` (`54,000` In / `11,200` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 5 (`5.1`–`5.8`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 130–150. Emit the 4-Line Pre-Flight Invariant Echo.
2. **TDD Implementation:**
   - `mcp/server_stdio.py`: Raw-byte UTF-8 line-buffered JSON-RPC 2.0 loop (`sys.stderr` logging only), 10MB raw-byte ceiling (`-32600` on breach), graceful `BrokenPipeError`/`EOFError`, `protocolVersion: "2024-11-05"`.
   - `mcp/server_sse.py`: Pure ASGI dual-layer 10MB guard (`Content-Length` + streaming chunk counter returning HTTP 413), `/v1/{sse,messages,health,ready}` + legacy root aliases, `hmac.compare_digest()` auth (`Bearer`, `X-API-Key`, `?apiKey=`) failing closed in prod, `SensitiveQueryParamFilter` on `uvicorn.access`, `asyncio.to_thread()` DB offloading, `SIGTERM`/`SIGINT` SSE drainage + `PRAGMA wal_checkpoint(TRUNCATE)`.
   - Register `tools/call` (`ingest_policy_document`, `adjudicate_claim`, `search_policy_corpus`, `get_claims_audit_summary`), `prompts/*` (`veritas_claims_adjudication_runbook`, `adjudication_rollback_procedure`), and `resources/*` (`veritas://audit/ledger`, `veritas://policies/risk-matrix`, `veritas://policies/corpus`, `veritas://claims/{claim_id}`, `veritas://runbooks/adjudication`).
   - Add `tests/test_mcp.py` and ensure `0` pytest warnings.
3. **Verification:** Run `ruff check`, `ruff format --check`, `mypy`, and `pytest -q --cov=src/veritas_claims_rag_mcp --cov-fail-under=90`.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 6`.
~~~

---

## Phase 6: Enterprise Observability & Persistent Ledger

> **Spec:** [`Enterprise_Blueprint.md` Phase 6 (L154–L160)](Enterprise_Blueprint.md#L154-L160) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.11` / Actual `$0.05` (`62,000` In / `14,500` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 6 (`6.1`–`6.4`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 154–160. Emit the 4-Line Pre-Flight Invariant Echo.
2. **TDD Implementation:**
   - `ledger/metrics.py`: Thread-safe `InMemoryClaimsLedger` accumulating batches, audited claims, payouts, and quarantines.
   - `ledger/rotator.py`: Daily `audit-YYYY-MM-DD.jsonl` rotation with `50MB` per-file ceiling and retention pruning (`AUDIT_LOG_MAX_RETENTION_DAYS=30`, `AUDIT_LOG_MAX_SIZE_MB=500`).
   - `ledger/store.py`: SQLite WAL (`PRAGMA journal_mode=WAL;`, `PRAGMA busy_timeout=5000;`), `PRAGMA user_version` (`v1 -> v2`) idempotent migrations, per-operation `FileLock` on WRITES only (`asyncio.to_thread()` offloaded), lock-free MVCC READS, `PASSIVE`/`TRUNCATE` WAL checkpoints.
   - `observability.py`: OpenTelemetry `ObservabilityManager` with `trace_span`/`async_trace_span` and explicit `.shutdown()` teardown.
   - Add `tests/test_observability_ledger.py`.
3. **Verification:** Run `ruff check`, `ruff format --check`, `mypy`, and `pytest -q --cov=src/veritas_claims_rag_mcp --cov-fail-under=90`.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 7`.
~~~

---

## Phase 7: Verification Suite & Enterprise CI/CD Hardening

> **Spec:** [`Enterprise_Blueprint.md` Phase 7 (L164–L173)](Enterprise_Blueprint.md#L164-L173) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.09` / Actual `$0.04` (`48,000` In / `9,500` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 7 (`7.1`–`7.7`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 164–173. Emit the 4-Line Pre-Flight Invariant Echo.
2. **TDD & CI/CD Deliverables:**
   - `tests/test_phase7_verification.py` & `tests/test_golden_evals.py` (`evals/golden_cases.json` `EVAL-001`–`EVAL-005`) enforcing `>= 90%` coverage.
   - `.github/workflows/ci.yml`: Matrix Python `3.13` (blocking) + `3.14` (`continue-on-error: true`), `uv.lock` frozen sync, `ruff`, `mypy`, `pytest --cov-fail-under=90`, `pip-audit`, PEP 639 license gate via `importlib.metadata`, scoped secret scan.
   - `Dockerfile` (non-root `sentinel` `UID/GID 10001`), `docker-compose.yml` (`read_only: true`, persistent `./data` & `./audit_logs`, `/health` & `/ready`), `.dockerignore`; build `veritas-claims-rag-mcp:latest` and verify live container `id` and HTTP 200 probes.
   - `docs/MANUAL_TESTING_GUIDE.md`: Windows PowerShell & POSIX Bash commands with synthetic `local-demo-*` secrets covering CLI, policy rejection, end-to-end RAG/MCP walkthrough, and `401`/`413`/`stdio` probes.
3. **Verification:** Run `ruff`, `mypy`, `pytest -q --cov=src/veritas_claims_rag_mcp --cov-fail-under=90`, license audit, secret scan, and Docker probe.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 8`.
~~~

---

## Phase 8: Turnkey Standard Enterprise Cloud Production Deployment

> **Spec:** [`Enterprise_Blueprint.md` Phase 8 (L177–L183)](Enterprise_Blueprint.md#L177-L183) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.08` / Actual `$0.02` (`22,000` In / `5,200` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 8 (`8.1`–`8.4`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 177–183. Emit the 4-Line Pre-Flight Invariant Echo.
2. **TDD & Deployment Deliverables:**
   - `docker-compose.prod.yml`: `mem_limit: 2048m`, `user: 10001:10001`, `read_only: true`, `./data:/app/data:rw`, `./audit_logs:/app/audit_logs:rw`, fail-closed production secrets.
   - `deploy/veritas-claims-rag-mcp-deploy.sh` (`--dry-run`, `--validate`, secret checks) + cloud manifests (`deploy/serverless-container.yaml`, `deploy/aws-ecs-task-definition.json`, `deploy/azure-container-app.yaml`, `deploy/gcp-cloud-run.yaml`) and `Dockerfile.serverless`.
   - `docs/EPHEMERAL_LEDGER_ARCHITECTURE.md`: Ephemeral storage vs. SQLite WAL durability and persistent volume sync.
   - `tests/test_phase8_deployment.py` + `bash -n` and `--dry-run` validation.
3. **Verification:** Run `ruff`, `mypy`, `pytest -q --cov=src/veritas_claims_rag_mcp --cov-fail-under=90`, and deployment dry-run checks.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 9`.
~~~

---

## Phase 9: Enterprise Security Hardening & Zero-Hallucination Guardrails

> **Spec:** [`Enterprise_Blueprint.md` Phase 9 (L187–L211)](Enterprise_Blueprint.md#L187-L211) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.08` / Actual `$0.03` (`38,000` In / `7,500` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 9 (`9.1`–`9.22`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 187–211. Emit the 4-Line Pre-Flight Invariant Echo.
2. **Hardening Verification & Regression Lock:**
   - Audit and lock all 22 Phase 9 controls across `src/veritas_claims_rag_mcp/` and `tests/`: dual-layer 10MB streaming guard, `hmac.compare_digest()` fail-closed auth, `SensitiveQueryParamFilter`, canonical HMAC-SHA256 signing + `<= 300s` anti-replay, `$2,500.00` auto-approval ceiling, `CatalogNotFoundError`, NFKC normalization, `ALLOWED_GEMINI_FIELDS` + OpenAPI 3.0 `anyOf` collapse, `<think>` stripping, and `.pre-commit-config.yaml`.
   - Ensure dedicated regression coverage validates every control without test mocking of internal guardrails.
3. **Verification:** Run `ruff check`, `ruff format --check`, `mypy`, and `pytest -q --cov=src/veritas_claims_rag_mcp --cov-fail-under=90`.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 10`.
~~~

---

## Phase 10: Cloud Production Release Documentation & Operational Sign-Off

> **Spec:** [`Enterprise_Blueprint.md` Phase 10 (L215–L221)](Enterprise_Blueprint.md#L215-L221) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.07` / Actual `$0.02` (`24,000` In / `5,200` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 10 (`10.1`–`10.3`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 215–221.
2. **Documentation & SRE Readiness Batch (explicit `encoding="utf-8"`):**
   - `docs/Cloud_Deployment_Guide.md`: End-to-end deployment for AWS ECS Fargate, Azure Container Apps, GCP Cloud Run, and Kubernetes, IAM least privilege, secrets management, GitHub Actions OIDC CI/CD, and rollback runbooks.
   - `Blueprint_Production_Readiness_Report.md`: 8-pillar SRE Production Readiness Review requiring `100/100` PASS across security, AI safety, FinOps guardrails, and concurrency bounds.
3. **Verification:** Run the full test suite (`< 15s` execution target), `ruff`, `mypy`, and link/schema verification.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 11`.
~~~

---

## Phase 11: Dedicated Post-Deployment Monitoring & Observability

> **Spec:** [`Enterprise_Blueprint.md` Phase 11 (L225–L251)](Enterprise_Blueprint.md#L225-L251) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.06` / Actual `$0.02` (`18,000` In / `4,000` Out)

~~~text
Act as a Principal AI Systems Architect, Lead SRE, and Staff Security Engineer executing Phase 11 (`11.1`–`11.5`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md` and `Enterprise_Blueprint.md` lines 225–251.
2. **Observability Manual Batch (`docs/MONITORING_AND_OBSERVABILITY.md`, explicit `encoding="utf-8"`):**
   - Document Four Golden Signals, CPU (`>80%` warn / `>95%` crit), `2048MB` RAM (`1750MB` OOM watchdog), `veritas_ledger.db-wal > 50MB`, `audit_logs/ > 500MB` or `> 30` days.
   - Document MCP/SSE telemetry (`< 500ms` heuristics, `< 3500ms` Gemini, `< 0.1%` error budget, HTTP `413`, HTTP `401` spike `> 5/min`), AI governance telemetry (`8192` token cap, `responseSchema` failures `> 0.5%`, fallback rate `> 2.0%`, quarantine/catalog alerts), HMAC tampering alerts, and OTLP/CloudWatch/PagerDuty routing.
3. **Verification:** Cross-check every metric/span name against `src/veritas_claims_rag_mcp/observability.py` and run `ruff`, `mypy`, `pytest -q --cov-fail-under=90`.
4. **Ledger & Handoff:** Update `AUDIT_REMEDIATION_LOG.md` and `PROJECT_MAP.md`, then emit the 5-Part Fresh-Session Handoff Prompt for `Execute Phase 12`.
~~~

---

## Phase 12: Cross-Model Adversarial Audit, Wrinkle Elimination & `v1.0.0` Release

> **Spec:** [`Enterprise_Blueprint.md` Phase 12 (L255–L270)](Enterprise_Blueprint.md#L255-L270) | [`modular_prompt.md` Section 6](modular_prompt.md#6-cross-model-adversarial-red-team-audit-prompt-phase-12) | **FinOps (`AUDIT_REMEDIATION_LOG.md`):** Est. `$0.08` / Actual `$0.03` (`45,000` In / `8,500` Out)

~~~text
Act as an Adversarial Principal Security Engineer and Lead SRE executing Phase 12 (`12.1`–`12.5`) for `veritas-claims-rag-mcp`.

1. **Context & Scope Loading:** Read `PROJECT_MAP.md`, `Enterprise_Blueprint.md` lines 255–270, and `modular_prompt.md` Section 6. Emit the 4-Line Pre-Flight Invariant Echo.
2. **Red-Team Audit & Finding-to-Regression Loop (`ADV-001`–`ADV-005`):**
   - Probe schemas, NFKC/punctuation exclusion bypasses, `Inf`/`NaN` monetary inputs, `$ref` cycles in `clean_gemini_schema()`, negative `Content-Length` handling, and `FileLock` coordination on shutdown `wal_checkpoint_truncate`.
   - Fix every confirmed finding in `src/veritas_claims_rag_mcp/` and lock each with permanent regression tests in `tests/test_phase12_adversarial.py`.
3. **Cross-Document Sync & Release Tagging (`v1.0.0`):**
   - Synchronize `README.md` (Section `1f` 4-tier HITL graph + installed-only stack inventory), `CHEATSHEET.md`, `PROJECT_MAP.md`, `CHANGELOG.md`, `Forensics.md`, `Blueprint_Production_Readiness_Report.md`, `docs/*.md`, and finalize `AUDIT_REMEDIATION_LOG.md` Section 3 (`$0.49` actual vs. `$1.15` estimate).
4. **Final Verification Gate:** Run `ruff check src/ tests/ && ruff format --check src/ tests/ && mypy src/ tests/ && pytest -q --tb=short --cov=src/veritas_claims_rag_mcp --cov-report=term:skip-covered --cov-fail-under=90` (verified `80 passed in 2.66s`, `0` warnings, `93.57%` coverage) before tagging `v1.0.0`.
~~~
