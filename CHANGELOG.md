# Changelog

All notable changes to `veritas-claims-rag-mcp` are documented in this file.

## [1.0.0] — 2026-12-02

### Capabilities & Architecture
- **Deterministic Claims Adjudication & Guardrails:** Enforces canonical `ActionType` allowlist (`APPROVE_STANDARD_PAYOUT`, `REQUEST_SUPPORTING_DOCS`, `ESCALATE_ADJUSTER_REVIEW`, `REFER_SIU_FRAUD_INVESTIGATION`, `DENY_POLICY_EXCLUSION`, `QUARANTINE_CLAIM`), `$2,500.00` auto-approval ceiling with `>= 0.90` citation confidence, deterministic `coinsurance_pct` payout math with `Inf`/`NaN` rejection, and 4-tier Traffic-Light HITL scoring (`GREEN #1b5e20`, `YELLOW #b26a00`, `RED #c62828`, `QUARANTINE #4a0007`).
- **Hybrid RAG & PII Redaction:** Bounded `< 4,000` token/batch UTF-8 Markdown/text and `pypdf` ingestion, SQLite FTS5 (BM25) + lightweight `numpy` dense cosine similarity (`128-d`), NFKC normalization, and deterministic masking of SSN, driver's license, bank routing numbers, and DOB before LLM inference or logging.
- **Tiered Resilient Reasoning:** Primary Gemini (`gemini-3.8-flash-high`) -> Secondary OpenRouter (`qwen-2.5-coder-32b-instruct`) -> Tertiary Deterministic Policy & SIU Fraud Heuristics (`100%` offline uptime), protected by a `1750MB` RAM ceiling watchdog and token/USD cost circuit breaker.
- **Dual-Transport MCP Server & Cryptographic Ledger:** UTF-8 `stdio` JSON-RPC 2.0 and FastAPI/Uvicorn SSE (`/v1/sse`, `/v1/messages`, `/v1/health`, `/v1/ready`) with `veritas://` resource URIs, timing-safe `hmac.compare_digest()` authentication, dual-layer `10MB` ASGI body guard, SQLite WAL + `FileLock` MVCC persistence, daily `audit-YYYY-MM-DD.jsonl` rotation, and canonical HMAC-SHA256 plan sealing (`<= 300s` anti-replay TTL).
- **Multi-Cloud & Serverless Deployment:** Hardened non-root `sentinel` (`UID 10001`) containers (`2048MB` ceiling, `readOnlyRootFilesystem: true`) with turnkey manifests for Docker Compose, Knative/Kubernetes, AWS ECS Fargate (`deploy/aws-ecs-task-definition.json`), Azure Container Apps (`deploy/azure-container-app.yaml`), and Google Cloud Run (`deploy/gcp-cloud-run.yaml`).

### Verification & Build FinOps Summary
- **Test & Quality Gates:** `80 passed` (`93.57%` branch/statement coverage, `>= 90%` gate), `0` `ruff` lint/format issues, `0` `mypy --strict` errors across `50` source files.
- **Build FinOps Ledger (`AUDIT_REMEDIATION_LOG.md`):** `$0.49` actual cumulative USD vs. `$1.15` initial estimate (`631,900` input / `124,000` output tokens across Phases `-1` through `12`).
