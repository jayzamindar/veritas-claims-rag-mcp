# Project Map (`PROJECT_MAP.md`)

> Compact (< 60-line) repository index for targeted line-range reads.

## Governance & Specifications
- `GEMINI.md` — Master Handbook, `[PROJECT_CONFIGURATION]`, Veritas Claims invariants
- `Enterprise_Blueprint.md` — 12-phase engineering roadmap & checklist
- `README.md` — Navigation hub, 4-tier HITL graph, stack inventory
- `CHEATSHEET.md` — Executive hook, module table, 12 interview Q&As
- `INTERVIEW.md` — 60s pitch, 8–10m screen-share walkthrough, 18 Q&As & checklist
- `modular_prompt.md` — Centralized PromptOps registry
- `BUILD_PROMPT.md` — Copy-pasteable Phase -1 through Phase 12 build prompt chain (`v1.0.0`)
- `AUDIT_REMEDIATION_LOG.md` — Feature/remediation ledger & Build Token/Cost FinOps Ledger
- `Forensics.md` — 5-pillar post-release forensic scorecard & Business Brief traceability matrix
- `CHANGELOG.md` — `v1.0.0` release capabilities, test/coverage proof & `$0.49` FinOps summary
- `Blueprint_Debug_Log.md` — Forensic edge-case & incident registry
- `Blueprint_Repo_Baseline_AuditReport.md` — 10-dimension baseline audit
- `docs/BUSINESS_BRIEF.md` — Approved Veritas Claims business brief
- `docs/URD.md` — User personas & workflows
- `docs/PRD.md` — Product KPIs, FS-1 to FS-8, v1 scope
- `docs/TRD.md` — Pydantic v2 contracts, payout math, HMAC, MCP specs
- `docs/ARCHITECTURE.md` — C4, HITL governance, SQLite MVCC Mermaid diagrams
- `docs/MANUAL_TESTING_GUIDE.md` — Windows PowerShell & POSIX Bash live demo & boundary probe runbook
- `docs/EPHEMERAL_LEDGER_ARCHITECTURE.md` — Serverless ephemeral storage, SQLite WAL & persistent volume sync guide
- `docs/MONITORING_AND_OBSERVABILITY.md` — Four Golden Signals, OpenTelemetry spans/metrics, AI/security thresholds & runbooks

## Source & Tests (Release `v1.0.0` / Phase 12 Complete)
- `pyproject.toml` — PEP 517/621 packaging, `pytest-timeout`, warning filters, `ruff`, `mypy`, CLI script
- `.env.example` / `uv.lock` — Clean env template & deterministic lockfile
- `.github/workflows/ci.yml` — Matrix CI (Py 3.13 blocking + 3.14 non-blocking), `ruff`, `mypy`, `pytest >= 90%`, `pip-audit`, PEP 639 license gate, scoped secret scan
- `Dockerfile` / `Dockerfile.serverless` / `docker-compose.yml` / `docker-compose.prod.yml` / `.dockerignore` — Non-root `sentinel` (`UID 10001`), `read_only: true`, `2048m` cap, persistent SQLite/audit volumes
- `deploy/veritas-claims-rag-mcp-deploy.sh` / `deploy/serverless-container.yaml` / `deploy/aws-ecs-task-definition.json` / `deploy/azure-container-app.yaml` / `deploy/gcp-cloud-run.yaml` — Turnkey cloud deploy script & AWS ECS Fargate, Azure Container Apps, GCP Cloud Run, and Knative manifests
- `config/policy_mappings.json` — Deterministic policy catalog (`auto`, `homeowners`, `renters`, `commercial_property`)
- `prompts/modules/` — Runtime PromptOps modules (`system_core`, `fallback_parser`, `claims_intake`, `coverage_exclusion_rag`, `siu_fraud_triage`, `guardrails_payout`)
- `src/veritas_claims_rag_mcp/__init__.py` — Package root & compatibility shims
- `src/veritas_claims_rag_mcp/config.py` — `pydantic-settings` fail-closed prod secrets, log retention & WAL ceilings
- `src/veritas_claims_rag_mcp/cli.py` — Click CLI (`adjudicate`, `ingest`, `run-mcp`, `--dry-run`)
- `src/veritas_claims_rag_mcp/observability.py` — OpenTelemetry `ObservabilityManager`, `trace_span`/`async_trace_span`, clean `.shutdown()`
- `src/veritas_claims_rag_mcp/models/` — `enums.py`, `claims.py`, `adjudication.py`, `audit.py`
- `src/veritas_claims_rag_mcp/rag/` — `pii_redactor.py`, `ingestor.py`, `retriever.py` (FTS5+numpy NFKC)
- `src/veritas_claims_rag_mcp/guardrails/` — `catalog.py`, `payout_calculator.py`, `risk_scorer.py`, `rollback.py`, `quarantine.py`
- `src/veritas_claims_rag_mcp/heuristics/` — `coverage_rules.py`, `exclusion_rules.py` (NFKC), `fraud_rules.py`, `engine.py`
- `src/veritas_claims_rag_mcp/reasoner/` — `prompt_compiler.py`, `client.py`, `openrouter.py`, `resilience.py`
- `src/veritas_claims_rag_mcp/ledger/` — `metrics.py` (`InMemoryClaimsLedger`), `rotator.py` (`audit-YYYY-MM-DD.jsonl` 50MB/30d/500MB), `store.py` (SQLite WAL, per-op `FileLock`, MVCC reads, `user_version=2`, checkpoints, HMAC-SHA256)
- `src/veritas_claims_rag_mcp/mcp/` — `server_stdio.py` (UTF-8 framing, `tools/*`, `prompts/*`, `resources/*`), `server_sse.py` (ASGI 10MB guard, auth, `uvicorn.access` filter, WAL drain)
- `evals/golden_cases.json` — Veritas Claims deterministic golden evaluation dataset (`EVAL-001`–`EVAL-005`)
- `tests/` — `test_phase1_foundation.py`, `test_phase2_*.py`, `test_reasoner.py`, `test_phase4_guardrails_rag.py`, `test_mcp.py`, `test_observability_ledger.py`, `test_phase7_verification.py`, `test_golden_evals.py`, `test_phase8_deployment.py`, `test_phase12_adversarial.py` (80 tests, 0 warnings, 93.57% cov)
