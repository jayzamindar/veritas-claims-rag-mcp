# Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)

> **Enterprise Claims Adjudication with Hybrid RAG, Deterministic Payout Guardrails, 4-Tier HITL Governance & Dual-Transport MCP**

---

## 0. Plain-English Overview & Real-World Use Cases

`veritas-claims-rag-mcp` helps insurance claims teams and enterprise gateways evaluate claims against policy documents without hallucinated payouts, missed exclusions, or leaked PII.

- **Claims Adjusters:** Automatically validates routine claims (`<= $2,500`) with verbatim policy clause citations and deterministic deductible/co-insurance math in `< 500ms`.
- **SIU Fraud Auditors:** Flags suspicious claims (`anomaly_indicator_count >= 2`, duplicate claim hash within `30` days, or filing within `14` days of policy inception) for SIU review.
- **Enterprise Gateways:** Exposes `ingest_policy_document`, `adjudicate_claim`, `get_claims_audit_summary`, and `search_policy_corpus` over `stdio` JSON-RPC 2.0 and authenticated FastAPI `/v1/sse`, sealing every decision with canonical HMAC-SHA256.

---

## 0a. System Context Diagram (Diagram 0)

```mermaid
flowchart LR
    User["Adjuster / SIU / MCP Gateway"] -->|"stdio JSON-RPC or HTTPS /v1/sse (<=10MB)"| MCP["MCP Server (server_stdio / server_sse)"]
    MCP -->|"NFKC + PII Masking"| RAG["Hybrid RAG (SQLite FTS5 + numpy cosine)"]
    RAG -->|"Top Clauses (<4k tokens)"| AI["3-Tier Reasoner (Gemini -> OpenRouter -> Rules)"]
    AI -->|"Proposed Decision"| Guard["GuardrailEngine (Enum, Math, Quarantine, HMAC)"]
    Guard -->|"filelock Write"| DB["SQLite WAL + Daily JSONL"]
```

---

## 1b–1e. Core Capabilities & Security Invariants

- **1b. Bounded Policy Ingestion (`< 4,000` tokens/batch):** Parses UTF-8 Markdown/text and text-based PDFs (`pypdf`; OCR out of scope for v1).
- **1c. PII Redaction & NFKC Normalization:** Masks SSN, driver's license, bank routing numbers, and DOB before LLM inference or logging; normalizes IDs via Unicode NFKC.
- **1d. 3-Tier Resilience Cascade:** Primary Gemini (`GEMINI_MODEL_NAME`, default `gemini-3.8-flash-high`, `thinkingBudget=2048`, `maxOutputTokens=8192`) -> Secondary OpenRouter (`openrouter/qwen-2.5-coder-32b-instruct`) -> Tertiary Deterministic Policy Rules (`$0.00` offline).
- **1e. Cryptographic Sealing & Anti-Replay:** Canonical JSON HMAC-SHA256 (`plan_digest`, `plan_signature`), `expires_at` (`TTL <= 300s`), and `plan_id` / `idempotency_key` deduplication.

---

## 1f. Architecture & Agent Execution Graph Walkthrough (Diagram 1 — Color-Coded 4-Tier HITL Governance)

Every claim adjudication passes through the `GuardrailEngine` 4-tier Traffic-Light risk matrix (`1–5` scale) before HMAC-SHA256 sealing:

```mermaid
flowchart TD
    Intake["Claim Intake + Policy Lookup"] --> Redact["PIIRedactor + NFKC Normalize"]
    Redact --> Retrieve["SQLite FTS5 + numpy Hybrid RAG"]
    Retrieve --> Reason["3-Tier Reasoner Cascade"]
    Reason --> Eval{"GuardrailEngine Risk Gate (1-5)"}
    Eval -->|"Risk 1: Payout <= $2500 & Cite >= 0.90"| Green["GREEN (#1b5e20): APPROVE_STANDARD_PAYOUT"]
    Eval -->|"Risk 2: Missing Docs / Exclusion Match"| Yellow["YELLOW (#b26a00): REQUEST_SUPPORTING_DOCS / DENY_POLICY_EXCLUSION"]
    Eval -->|"Risk 3-4: >$2500 / SIU Fraud Trigger"| Red["RED (#c62828): ESCALATE_ADJUSTER_REVIEW / REFER_SIU_FRAUD_INVESTIGATION"]
    Eval -->|"Risk 5: Invalid Enum / Injection / Missing Rollback"| Quar["QUARANTINE (#4a0007): QUARANTINE_CLAIM"]
    Green --> Seal["Deterministic Overwrite + HMAC-SHA256 Seal"]
    Yellow --> Seal
    Red --> Seal
    Quar --> Seal

    classDef green fill:#1b5e20,color:#ffffff,stroke:#0d3b12;
    classDef yellow fill:#b26a00,color:#ffffff,stroke:#7a4800;
    classDef red fill:#c62828,color:#ffffff,stroke:#8e0000;
    classDef quarantine fill:#4a0007,color:#ffffff,stroke:#260003;
    class Green green;
    class Yellow yellow;
    class Red red;
    class Quar quarantine;
```

- **`GREEN` (`#1b5e20`, Risk 1):** `APPROVE_STANDARD_PAYOUT` — `net_payout_usd <= 2500.00`, `citation_confidence >= 0.90`, `policy_active == True`, `missing_docs == False`.
- **`YELLOW` (`#b26a00`, Risk 2):** `REQUEST_SUPPORTING_DOCS`, `DENY_POLICY_EXCLUSION` — deterministic missing-doc request or verbatim exclusion denial.
- **`RED` (`#c62828`, Risk 3–4):** `ESCALATE_ADJUSTER_REVIEW` (Risk 3), `REFER_SIU_FRAUD_INVESTIGATION` (Risk 4) — requires human adjuster/SIU review and rollback/escalation steps.
- **`QUARANTINE` (`#4a0007`, Risk 5):** `QUARANTINE_CLAIM` — fail-closed quarantine on unlisted `ActionType`, prompt injection, or missing mandatory mitigation.

---

## 2a. AI Failure Modes & Guardrail Defense Matrix

| Threat / Failure Mode | Deterministic Defense |
|---|---|
| **LLM Payout / Clause Hallucination** | `GuardrailEngine` unconditionally overwrites `execution_payload` fields using Python math and retrieved clauses. |
| **Memory Exhaustion (`> 2048MB` RAM)** | SQLite FTS5 + `numpy` (~50MB RAM), 10MB streaming body cap (HTTP 413), `1750MB` RAM watchdog, `8192` token cap. |
| **SQLite Writer Starvation / Locks** | WAL mode (`PRAGMA journal_mode=WAL`), lock-free MVCC reads, per-op `filelock.FileLock` writes offloaded via `asyncio.to_thread()`. |
| **Replay / Tampering / Auth Timing** | Canonical JSON HMAC-SHA256, `TTL <= 300s`, `plan_id` idempotency, `hmac.compare_digest()`, `?apiKey=***` log filter. |

---

## 3a. Runtime Stack (Verified Against `pyproject.toml` & `src/`)

- **Validation & Config:** `pydantic` v2 (`extra="forbid", frozen=True`), `pydantic-settings`, `python-dotenv` — strict zero-hallucination data contracts and fail-closed production secrets.
- **Hybrid RAG:** SQLite FTS5 (BM25) + `numpy` dense cosine similarity + `pypdf` — ~50MB RAM footprint, avoiding PyTorch/Chroma OOM risk under the `2048MB` ceiling.
- **Transport & CLI:** `fastapi`, `uvicorn[standard]`, `click`, `httpx` — async non-blocking `/v1/sse` + `stdio` JSON-RPC 2.0 + CLI.
- **Persistence & Locking:** `sqlite3` (WAL mode) + `filelock` — zero external SaaS DB dependencies, per-operation write locks with MVCC reads.
- **Observability:** `opentelemetry-api`, `opentelemetry-sdk` — structured spans (`trace_span` / `async_trace_span`) and JSON audit logging.

## 3b. Production Engineering Toolchain

- **Lint, Type & Test Gates:** `ruff`, `mypy` (strict), `pytest`, `pytest-asyncio`, `pytest-cov` (`>= 90%` coverage gate), `pytest-timeout` (`15s` thread timeout).

---

## 4a. Annotated Repository Structure

- `src/veritas_claims_rag_mcp/` — Core package (`models/`, `rag/`, `guardrails/`, `heuristics/`, `reasoner/`, `ledger/`, `mcp/`, `config.py`, `observability.py`, `cli.py`).
- `config/policy_mappings.json` & `prompts/modules/` — Deterministic policy catalog and PromptOps templates.
- `evals/golden_cases.json` & `tests/` — Deterministic golden evaluation cases and regression test suites.
- `deploy/` & `Dockerfile*` — Non-root `sentinel` (`UID 10001`) container images, compose files, and Knative/Cloud Run manifest.

## 4b. Core Specifications & Governance Hub

### Core Specifications (`docs/`)
- [Business Brief](docs/BUSINESS_BRIEF.md) — Approved domain requirements, `ActionType` Enum, and thresholds.
- [User Requirements Document (URD)](docs/URD.md) — Target personas, workflows, and user expectations.
- [Product Requirements Document (PRD)](docs/PRD.md) — KPIs, FS-1 to FS-8, and v1 scope boundaries.
- [Technical Requirements Document (TRD)](docs/TRD.md) — Exact Pydantic v2 contracts, payout math, HMAC formulas, and MCP specs.
- [System Architecture](docs/ARCHITECTURE.md) — Sequential Mermaid C4, HITL governance, and SQLite MVCC diagrams.
- [Manual Testing Guide](docs/MANUAL_TESTING_GUIDE.md) — Copy-pasteable Windows PowerShell & POSIX Bash live demo and boundary probe runbook.
- [Ephemeral Ledger Architecture](docs/EPHEMERAL_LEDGER_ARCHITECTURE.md) — Serverless ephemeral storage, SQLite WAL & persistent volume sync guide.
- [Monitoring & Observability](docs/MONITORING_AND_OBSERVABILITY.md) — Four Golden Signals, OpenTelemetry spans/metrics, and runbooks.
- [Cloud Deployment Guide](docs/Cloud_Deployment_Guide.md) — Standard Enterprise Cloud deployment, OIDC CI/CD, and rollback runbook.

### Governance, Audits & Logs
- [GEMINI.md](GEMINI.md) — Universal Enterprise Master Handbook & Veritas Claims domain invariants.
- [Enterprise Blueprint](Enterprise_Blueprint.md) — 12-phase engineering roadmap and checklist.
- [Project Map](PROJECT_MAP.md) — Compact repository file-to-symbol index.
- [Architect Cheatsheet](CHEATSHEET.md) — Executive hook, module table, and 12 interview Q&As.
- [Interview Guide](INTERVIEW.md) — 60-second pitch, 8–10 minute screen-share walkthrough, 18 Q&As, and pre-call checklist.
- [Baseline Audit Report](Blueprint_Repo_Baseline_AuditReport.md) — 10-dimension repository baseline grades.
- [Production Readiness Report](Blueprint_Production_Readiness_Report.md) — 8-pillar SRE production sign-off (`100 / 100 PASS`).
- [Audit & Remediation Ledger](AUDIT_REMEDIATION_LOG.md) — Chronological changes & Build Token/Cost FinOps Ledger.
- [Debug & Loophole Log](Blueprint_Debug_Log.md) — Forensic edge-case and incident registry.
- [Modular Prompt Registry](modular_prompt.md) — Centralized PromptOps catalog.
