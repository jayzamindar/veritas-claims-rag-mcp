# Repository Baseline Audit Report (`Blueprint_Repo_Baseline_AuditReport.md`)

**Project:** Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)
**Audit Date:** 2026-12-02
**Auditor:** Principal AI Systems Architect, Lead SRE & Staff Security Engineer
**Phase:** Phase 0.1 (Initial Governance & Spec Baseline)

---

## 1. Executive Summary

The repository has been initialized with the Universal Enterprise Master Handbook (`GEMINI.md`), adapted for the **Veritas Claims** domain (`ActionType` Enum, 4-tier Traffic-Light HITL governance, deterministic payout math, PII redaction, and `veritas://` MCP URI prefix), and backed by Phase 0 specifications (`docs/URD.md`, `docs/PRD.md`, `docs/TRD.md`, `docs/ARCHITECTURE.md`). Application source modules (`src/veritas_claims_rag_mcp/`), `pyproject.toml`, and `tests/` are queued for Phases 1–7.

---

## 2. 10-Dimension Enterprise Baseline Evaluation

| # | Dimension | Grade | Current State | Remediation / Next Phase |
|---|---|---|---|---|
| 1 | **Domain Contract & Zero-Hallucination Spec** | `A` | 6-action `ActionType` Enum, deterministic payout formula, and `GuardrailEngine` overwrite rules defined in `GEMINI.md` & `docs/TRD.md`. | Implement Pydantic v2 contracts in Phase 2.1. |
| 2 | **AI Resilience & Fallback Cascade** | `A-` | 3-tier cascade (Gemini -> OpenRouter -> Deterministic Policy Rules) + circuit breakers specified. | Implement `reasoner/` & `heuristics/` in Phases 3–4. |
| 3 | **RAG & Memory Budget (`<= 2048MB`)** | `A` | SQLite FTS5 (BM25) + lightweight `numpy` dense cosine (~50MB RAM) selected; PyTorch bloat rejected. | Implement `rag/` & `1750MB` watchdog in Phases 2–4. |
| 4 | **Cryptographic Integrity & Anti-Replay** | `A` | Canonical JSON HMAC-SHA256, `TTL <= 300s`, `plan_id` nonce, and `hmac.compare_digest` specified. | Implement signing & tests in Phase 4.8. |
| 5 | **Transport Security & 10MB Cap** | `A-` | Dual-layer 10MB cap (`Content-Length` + streaming counter) & `?apiKey=***` redaction specified. | Implement `mcp/` & `tests/test_mcp.py` in Phase 5. |
| 6 | **Concurrency & Persistence (SQLite WAL)** | `A` | Write-only per-op `filelock.FileLock` + `asyncio.to_thread()` + lock-free MVCC reads specified. | Implement `ledger/store.py` in Phase 6.3. |
| 7 | **Packaging & Supply-Chain Hygiene** | `C` | `src/veritas_claims_rag_mcp/__init__.py` and `tests/__init__.py` exist; `pyproject.toml` & lockfile pending. | Complete Phase 1 (`pyproject.toml`, `.env.example`, `.gitignore`, lockfile). |
| 8 | **Automated Test & Coverage Gate (`>=90%`)** | `C` | TDD gates & `pytest-timeout` defined; test suite pending Phase 1–7 code. | Author unit/security/eval tests in Phases 2–7. |
| 9 | **Observability & Audit Retention** | `A-` | Four Golden Signals, OTel spans, and `50MB`/file + `500MB`/`30d` JSONL rotation specified. | Implement `observability.py` & `docs/MONITORING_AND_OBSERVABILITY.md` in Phases 6 & 11. |
| 10 | **Documentation & Cross-Link Integrity** | `A` | `README.md`, `CHEATSHEET.md`, `PROJECT_MAP.md`, and `docs/*.md` synchronized. | Maintain sync through Phase 12.5. |

---

## 3. Technical Debt Backlog

1. **TD-001 (Phase 1):** Author `pyproject.toml`, `.env.example`, `.gitignore`, and deterministic lockfile.
2. **TD-002 (Phase 2–4):** Implement Pydantic v2 schemas, `rag/` (SQLite FTS5 + `numpy` + `pypdf` + `PIIRedactor`), `guardrails/`, and `heuristics/`.
3. **TD-003 (Phase 5–7):** Implement `mcp/` dual-transport, `ledger/store.py`, CI/CD workflow, and `>= 90%` pytest coverage.
