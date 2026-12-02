# Business Brief — Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)

## 1. Business Problem
- **Problem Statement:** Enterprise insurance claims teams face slow manual policy lookups, inconsistent deductible/exclusion math, and high compliance risk from ungrounded LLM summaries or PII leakage.
- **Target Personas:** Claims Adjusters, Special Investigations Unit (SIU) Auditors, and Enterprise Integration Gateways.
- **Success Metrics (KPIs):** < 500ms deterministic policy validation, 100% verbatim policy clause citations, zero PII leakage in logs, and zero unauthorized payouts.

## 2. Core Workflows
1. **Claim & Document Ingestion:** Normalize inbound claim payloads (NFKC), redact SSN/DOB/policyholder PII, enforce idempotency keys, and index UTF-8 Markdown/text and text-based PDFs (`pypdf`) into bounded chunks (< 4,000 tokens/batch).
2. **RAG Retrieval & Multi-Tier Reasoning:** Retrieve matching policy coverage clauses and exclusions via hybrid SQLite FTS5 (BM25) + lightweight `numpy` dense cosine similarity with verbatim citations; cascade from Primary Gemini -> Secondary OpenRouter -> Tertiary Deterministic Policy Rules.
3. **Deterministic Adjudication & Guardrails:** Python deterministically computes deductible, co-insurance (`coinsurance_pct`, default `1.0`), and net payout, assigns Traffic-Light risk tiers (`GREEN`, `YELLOW`, `RED`, `QUARANTINE`), overwrites payout/denial notices, and seals decisions with HMAC-SHA256.

## 3. Domain Action Enums (`ActionType`)
- `APPROVE_STANDARD_PAYOUT` — Valid covered claim <= $2,500 with verified citations (Tier: `GREEN`, Risk: 1)
- `REQUEST_SUPPORTING_DOCS` — Valid coverage, missing required receipt/police report (Tier: `YELLOW`, Risk: 2)
- `ESCALATE_ADJUSTER_REVIEW` — Payout > $2,500 or partial exclusion ambiguity (Tier: `RED`, Risk: 3)
- `REFER_SIU_FRAUD_INVESTIGATION` — `anomaly_indicator_count >= 2`, duplicate claim hash within 30 days, or claim filed within 14 days of policy inception (Tier: `RED`, Risk: 4)
- `DENY_POLICY_EXCLUSION` — Explicit policy exclusion matched with verbatim clause citation (Tier: `YELLOW`, Risk: 2)
- `QUARANTINE_CLAIM` — Unlisted action, prompt injection, or missing mandatory mitigation (Tier: `QUARANTINE`, Risk: 5)

## 4. Domain Rules & Thresholds
- **Auto-Approval Ceiling:** `net_payout_usd <= 2500.00` AND `citation_confidence >= 0.90` AND `policy_active == True`.
- **Mandatory Deductible & Co-Insurance Math:** `net_payout_usd = max(0.0, (min(claimed_amount_usd, coverage_limit_usd) - deductible_usd) * coinsurance_pct)` computed strictly in Python.
- **PII Redaction:** Mask SSN, driver's license, bank routing numbers, and DOB before LLM inference or SQLite/JSONL logging.

## 5. Target Cloud & Database
- **Deployment Target:** Standard Enterprise Cloud (`2048MB` RAM, `8192` max output tokens)
- **Relational / Audit Store:** SQLite WAL (`data/veritas_ledger.db`)
- **Vector / Knowledge Store:** SQLite FTS5 (BM25) + lightweight `numpy` dense cosine similarity (~50MB RAM, zero external SaaS dependencies)
- **MCP URI Prefix:** `veritas://`
