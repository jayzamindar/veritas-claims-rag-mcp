# User Requirements Document (`docs/URD.md`)

**Project:** Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)
**Version:** `1.0.0`
**Status:** Approved Baseline (Phase 0.4)

---

## 1. Purpose & Scope

`veritas-claims-rag-mcp` is an enterprise insurance claims Retrieval-Augmented Generation (RAG) and Model Context Protocol (MCP) adjudication engine. It ingests policy documents (UTF-8 Markdown/text and text-based PDFs via `pypdf`), retrieves verbatim coverage and exclusion clauses via hybrid SQLite FTS5 (BM25) + lightweight `numpy` dense cosine similarity, reasons through a 3-tier fallback cascade (Gemini -> OpenRouter -> Deterministic Policy Rules), enforces deterministic payout math and 4-tier Traffic-Light HITL guardrails, and seals every decision with canonical HMAC-SHA256 signatures.

---

## 2. Target Personas

| Persona | Primary Goals | Key Workflows | Security / Compliance Needs |
|---|---|---|---|
| **Claims Adjuster** | Rapidly adjudicate routine claims (`<= $2,500`) with verbatim clause citations and review `YELLOW`/`RED` escalations. | Submit claim intake via CLI or MCP tool `adjudicate_claim`; inspect `execution_payload["adjudication_notice"]` and `clause_citations`. | Zero manual deductible math errors; clear escalation reasons. |
| **SIU Fraud Auditor** | Receive deterministic, evidence-backed referrals for suspicious or duplicate claims. | Review `REFER_SIU_FRAUD_INVESTIGATION` (`RED`, Risk 4) decisions and query `veritas://audit/ledger` and `veritas://claims/{claim_id}`. | Full audit trail in SQLite WAL + daily JSONL; zero PII leakage in logs. |
| **Enterprise Integration Gateway** | Connect desktop MCP clients (`stdio`) or remote services (`SSE`) with strict auth, 10MB payload caps, and idempotency. | Call `/v1/sse` + `/v1/messages` with `Authorization: Bearer` / `X-API-Key` and verify `plan_signature` + `expires_at` (`<= 300s`). | Timing-safe auth (`hmac.compare_digest`), 10MB body cap, anti-replay nonces. |

---

## 3. Core User Workflows

### Workflow 1: Policy Corpus Ingestion (`ingest_policy_document`)
1. Operator supplies a UTF-8 Markdown/text file or text-based PDF (`pypdf`).
2. System validates file path safety (`Path.is_relative_to`) and size (`<= 10MB`), chunks text into bounded batches (`< 4,000` tokens/batch), and indexes chunks into SQLite FTS5 + `numpy` dense vector storage.
3. Operator receives chunk count and corpus URI (`veritas://policies/corpus`).

### Workflow 2: Claims Adjudication (`adjudicate_claim`)
1. Caller submits a claim payload with `plan_id` / `idempotency_key`, policy ID, claimed amount, and incident narrative.
2. System normalizes identifiers (Unicode NFKC), redacts PII (SSN, driver's license, bank routing numbers, DOB), and checks idempotency cache.
3. Hybrid RAG retrieves top-matching policy coverage and exclusion clauses with verbatim citations.
4. Reasoner executes Primary Gemini (`thinkingBudget=2048`, `maxOutputTokens=8192`) -> Secondary OpenRouter -> Tertiary Deterministic Policy Rules.
5. `GuardrailEngine` validates `ActionType`, enforces deterministic payout math and SIU/auto-approval floors, overwrites `execution_payload`, assigns Traffic-Light risk tier (`GREEN` / `YELLOW` / `RED` / `QUARANTINE`), and seals with HMAC-SHA256 (`TTL <= 300s`).

### Workflow 3: Audit & Ledger Inspection
1. Auditors read `veritas://audit/ledger` or run `get_claims_audit_summary`.
2. Reads execute lock-free via SQLite WAL MVCC while writes use per-operation `filelock.FileLock` offloaded via `asyncio.to_thread()`.

---

## 4. Non-Functional User Expectations

- **Latency:** `< 500ms` deterministic policy validation; `< 3500ms` p99 AI reasoning.
- **Availability:** `100%` offline uptime via Tertiary Deterministic Policy Rules.
- **Portability:** Single non-root container (`<= 2048MB` RAM) with cross-platform UTF-8 I/O (`encoding="utf-8"`).
