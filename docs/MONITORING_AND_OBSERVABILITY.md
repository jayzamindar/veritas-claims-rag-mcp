# Post-Deployment Monitoring & Observability Manual (`docs/MONITORING_AND_OBSERVABILITY.md`)

**Project:** Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)
**Phase:** Phase 11 — Dedicated Post-Deployment Monitoring & Observability
**Runtime Baseline:** `python:3.13-slim`, non-root `sentinel:sentinel` (`UID 10001`), `read_only: true` root filesystem, `2048MB` (`2048Mi`) memory ceiling, Uvicorn on port `8080`.

---

## 1. Observability Architecture & Shipped Instrumentation

`veritas_claims_rag_mcp` instruments traces, metrics, and sanitized structured logs using the OpenTelemetry API/SDK (`opentelemetry-api`, `opentelemetry-sdk`) and FastAPI/Starlette middleware. No unshipped or external APM agents are required in-process; telemetry is collected via [`ObservabilityManager`](../src/veritas_claims_rag_mcp/observability.py), [`InMemoryClaimsLedger`](../src/veritas_claims_rag_mcp/ledger/metrics.py), and [`create_app`](../src/veritas_claims_rag_mcp/mcp/server_sse.py).

### 1.1 OpenTelemetry Tracer & Meter Inventory
Defined in [`src/veritas_claims_rag_mcp/observability.py`](../src/veritas_claims_rag_mcp/observability.py) under service resource `service.name = "veritas-claims-rag-mcp"`:

| Signal | Instrument Name | Type | Unit / Labels | Source Location |
| :--- | :--- | :--- | :--- | :--- |
| Metric | `veritas.operation.count` | Counter | `{"operation": <span_name>}` | `ObservabilityManager.trace_span` / `async_trace_span` |
| Metric | `veritas.operation.errors` | Counter | `{"operation": <span_name>}` | `ObservabilityManager.trace_span` / `async_trace_span` |
| Metric | `veritas.operation.duration_ms` | Histogram | `ms`, `{"operation": <span_name>}` | `ObservabilityManager.trace_span` / `async_trace_span` / `record_adjudication_telemetry` |
| Metric | `veritas.adjudication.count` | Counter | `{"action_type", "tier", "engine_used", "quarantined"}` | `ObservabilityManager.record_adjudication_telemetry` |
| Span | `ledger.record_plan` | Sync Span | `plan_id`, `claim_id`, `action_type`, `tier` | [`src/veritas_claims_rag_mcp/ledger/store.py`](../src/veritas_claims_rag_mcp/ledger/store.py) |
| Span | `ledger.wal_checkpoint` | Sync Span | `mode` (`PASSIVE` \| `TRUNCATE`) | [`src/veritas_claims_rag_mcp/ledger/store.py`](../src/veritas_claims_rag_mcp/ledger/store.py) |

- **Deterministic Shutdown:** `ObservabilityManager.shutdown()` (and module-level `shutdown_observability()`) acquires `_shutdown_lock` and flushes/closes `TracerProvider` and `MeterProvider` idempotently.

### 1.2 In-Memory Claims & FinOps Ledger Snapshot
[`InMemoryClaimsLedger.snapshot()`](../src/veritas_claims_rag_mcp/ledger/metrics.py) returns an immutable `LedgerMetricsSnapshot` (`ConfigDict(extra="forbid", frozen=True)`) tracking:
- `total_batches_processed`, `claims_adjudicated`, `quarantined_count`
- `cumulative_claimed_usd`, `cumulative_net_payout_usd`, `cumulative_savings_realized_usd`
- `tier_counts` (`GREEN`, `YELLOW`, `RED`, `QUARANTINE`), `action_counts`, `engine_counts` (`primary`, `secondary`, `tertiary`)

---

## 2. Four Golden Signals Mapping

| Golden Signal | Primary Indicators | Target / SLO | Alert Threshold |
| :--- | :--- | :--- | :--- |
| **Latency** | `veritas.operation.duration_ms` (p50, p95, p99) | Heuristics `< 500 ms`; Gemini reasoning `< 3500 ms` | Warning: p95 `> 3000 ms` (5m); Critical: p99 `> 5000 ms` (5m) |
| **Traffic** | `veritas.operation.count`, `veritas.adjudication.count`, `active_sse_streams` | Bounded by `containerConcurrency: 20` | Warning: `active_sse_streams >= 18` per pod; scale-out trigger at `target: 20` |
| **Errors** | HTTP 4xx/5xx rate, `veritas.operation.errors`, fallback rate | Error budget `< 0.1%` (5xx); fallback `< 2.0%` | Critical: 5xx `> 0.1%` or any `HMAC` verification failure |
| **Saturation** | Container RSS vs. `2048MB` ceiling, CPU %, WAL size, `audit_logs/` disk | RSS `< 1750MB` (`85.4%`), WAL `<= 50MB`, JSONL `<= 500MB` | Warning: CPU `> 80%` / RSS `>= 1536MB`; Critical: CPU `> 95%` / RSS `>= 1750MB` |

---

## 3. Infrastructure & Container Health Monitoring (Phase 11.2)

Grounded in [`src/veritas_claims_rag_mcp/config.py`](../src/veritas_claims_rag_mcp/config.py), [`src/veritas_claims_rag_mcp/reasoner/resilience.py`](../src/veritas_claims_rag_mcp/reasoner/resilience.py), [`src/veritas_claims_rag_mcp/ledger/rotator.py`](../src/veritas_claims_rag_mcp/ledger/rotator.py), and [`docs/Cloud_Deployment_Guide.md`](Cloud_Deployment_Guide.md):

| Resource | Shipped Limit / Constant | Warning Threshold | Critical Threshold & Automated Action |
| :--- | :--- | :--- | :--- |
| **CPU Utilization** | `2` vCPU limit (`500m` request) | `> 80%` sustained for 5m | `> 95%` sustained for 3m — trigger horizontal scale-out (`maxScale: 10`) |
| **Memory (RSS)** | `2048MB` (`2048Mi`) container ceiling | `> 1536MB` (`75%`) | `>= 1750MB` (`RAM_WATCHDOG_MB = 1750.0`, ~`85.4%`–`88%`) — watchdog aborts active LLM reasoning round and cascades to Secondary/Tertiary engine |
| **SQLite WAL Size** | `WAL_CHECKPOINT_THRESHOLD_MB = 50` (`50 * 1024 * 1024` bytes) | `> 40MB` (`veritas_ledger.db-wal`) | `> 50MB` — `LedgerStore` triggers `PRAGMA wal_checkpoint(...)` under `FileLock` (`FILELOCK_TIMEOUT_SEC = 10.0`); `SIGTERM` runs `wal_checkpoint_truncate` |
| **JSONL Audit Dir** | `AUDIT_LOG_MAX_SIZE_MB = 500`, `AUDIT_LOG_MAX_RETENTION_DAYS = 30`, `AUDIT_LOG_MAX_FILE_SIZE_MB = 50` | `> 400MB` (`80%` quota) or file age `>= 28 days` | `> 500MB` or age `> 30 days` — `JsonlAuditRotator.prune()` deletes expired/oldest `audit-YYYY-MM-DD.jsonl` files; alert if pruning fails or disk PVC `> 85%` |

### 3.1 Health & Readiness Probes
Exposed unauthenticated by [`src/veritas_claims_rag_mcp/mcp/server_sse.py`](../src/veritas_claims_rag_mcp/mcp/server_sse.py):

- **Liveness / Startup (`GET /v1/health` and `GET /health`):**
  Returns `{"status": "ok", "version": __version__, "db_status": "ok" | "uninitialized", "active_sse_streams": <int>}`.
  - Alert immediately if HTTP status `!= 200`, `db_status` fails SQLite `SELECT 1;`, or container restart count `>= 3` in 10 minutes.
- **Readiness (`GET /v1/ready` and `GET /ready`):**
  Returns `{"status": "ready", "model": cfg.GEMINI_MODEL_NAME, "environment": cfg.ENVIRONMENT}`.
  - Used by load balancers and Kubernetes/Knative to verify configuration initialization (`ENVIRONMENT=production` fail-closed secret validation passed).

---

## 4. API & MCP Transport Telemetry (Phase 11.3)

All HTTP/SSE and JSON-RPC 2.0 traffic flows through `create_app()` in [`src/veritas_claims_rag_mcp/mcp/server_sse.py`](../src/veritas_claims_rag_mcp/mcp/server_sse.py):

| Telemetry Signal | Implementation Mechanism | Target / Threshold | Alert Rule |
| :--- | :--- | :--- | :--- |
| **Request Throughput & Latency** | `veritas.operation.count` & `veritas.operation.duration_ms` | Heuristics `< 500 ms`; Gemini `< 3500 ms` | Page on p99 `> 5000 ms` for 5m |
| **HTTP 4xx / 5xx Error Rate** | FastAPI status codes + `veritas.operation.errors` | 5xx error budget `< 0.1%` | Page if 5xx `> 0.1%` over 5m window |
| **HTTP 413 Payload Too Large** | `MaxBodySizeMiddleware` (`MAX_PAYLOAD_SIZE_BYTES = 10_485_760`, 10MB dual-layer `Content-Length` + streaming byte counter) | `0` unexpected breaches | Warning on `>= 5` HTTP 413 responses in 5m (potential DoS or oversized batch) |
| **HTTP 401 Auth Failure Spikes** | `_verify_auth()` (`hmac.compare_digest` against `MCP_API_KEY`) | Baseline `< 1/min` | **Security Alert:** `> 5` HTTP 401 responses/minute (potential brute-force / credential stuffing) |
| **Active SSE Connections** | `app.state.active_sse_streams` on `/v1/sse` (`/sse`), reported in `/v1/health` | `< 20` per instance | Warning at `>= 18`; graceful `SIGTERM` drains streams (up to `20 * 0.05s = 1.0s`) before `wal_checkpoint_truncate` |
| **Access Log Redaction** | `SensitiveQueryParamFilter` attached idempotently to `uvicorn.access` | `100%` `?apiKey=...` masked to `?apiKey=***` | Critical alert if raw `apiKey` token pattern ever appears in shipped logs |

---

## 5. AI & Model Governance Telemetry (Phase 11.4)

Grounded in [`src/veritas_claims_rag_mcp/config.py`](../src/veritas_claims_rag_mcp/config.py), [`src/veritas_claims_rag_mcp/reasoner/resilience.py`](../src/veritas_claims_rag_mcp/reasoner/resilience.py), and [`src/veritas_claims_rag_mcp/ledger/metrics.py`](../src/veritas_claims_rag_mcp/ledger/metrics.py):

| Governance Metric | Shipped Configuration / Ceiling | Alert Threshold |
| :--- | :--- | :--- |
| **Token & Daily Cost Circuit Breaker** | `MAX_SESSION_TOKEN_BUDGET = 500_000` tokens/session; `DAILY_API_COST_LIMIT_USD = 10.00` USD/day | Warning at `80%` (`400_000` tokens or `\$8.00/day`); Critical/Trip at `100%` (`500_000` tokens or `\$10.00/day`) |
| **Per-Request Output & Thinking Cap** | `MAX_OUTPUT_TOKENS = 8192`, `GEMINI_THINKING_BUDGET = 2048` (`GEMINI_MODEL_NAME=gemini-3.8-flash-high`) | Alert if output truncation (`MAX_OUTPUT_TOKENS` hit) exceeds `1.0%` of requests |
| **`responseSchema` Validation Failure** | Strict Pydantic v2 validation (`extra="forbid"`, `frozen=True`) | Alert if schema validation failure rate `> 0.5%` over 15m |
| **Gemini 429/503 Rate Limits & Retries** | Exponential backoff + jitter (3 attempts) before cascade | Warning on `>= 3` rate-limit retries/min; Critical if sustained `> 5m` |
| **Fallback Cascade Frequency** | `engine_counts` (`primary` -> `secondary` OpenRouter -> `tertiary` Deterministic Heuristics) | Alert if non-primary fallback rate (`secondary + tertiary`) `> 2.0%` in production |
| **Quarantine & Catalog Errors** | `quarantined_count` in `LedgerMetricsSnapshot` & `veritas.adjudication.count{quarantined="true"}`; `CatalogNotFoundError` | Warning if quarantine rate `> 10%` (drift/bad inputs); Critical on any `CatalogNotFoundError` spike |

---

## 6. Security & Audit Integrity Telemetry (Phase 11.5)

1. **HMAC-SHA256 Signature Verification Failures:**
   - Every `AdjudicationPlan` and webhook payload is sealed with canonical JSON (`sort_keys=True, separators=(',', ':'), ensure_ascii=False`) using `PLAN_SIGNING_SECRET` / `VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET`, verified via `hmac.compare_digest()`, and bounded by `expires_at <= 300s` + unique `plan_id`.
   - **Alert Policy:** **Severity P1 (Immediate Page)** on **any** HMAC verification failure or signature mismatch (potential payload tampering or secret rotation drift).
2. **Prompt-Injection & PII Redaction Triggers:**
   - Monitor [`src/veritas_claims_rag_mcp/rag/pii_redactor.py`](../src/veritas_claims_rag_mcp/rag/pii_redactor.py) and NFKC normalization rules in [`src/veritas_claims_rag_mcp/heuristics/exclusion_rules.py`](../src/veritas_claims_rag_mcp/heuristics/exclusion_rules.py) for suspicious instruction tags or obfuscated exclusion-bypass attempts.
   - **Alert Policy:** Warning on `>= 5` injection-sanitization triggers from a single source/session within 10 minutes.
3. **Fail-Closed Startup Failures:**
   - Monitor container startup logs for `RuntimeError` raised by `Settings.validate_production_secrets()` when `ENVIRONMENT=production` has missing or default secrets.

---

## 7. Alert Routing & Incident Runbooks

### 7.1 Alert Routing Matrix
- **OpenTelemetry OTLP Collectors:** Export `ObservabilityManager` spans/metrics via OTLP/gRPC or OTLP/HTTP to your environment collector (CloudWatch / Azure Monitor / Prometheus + Grafana).
- **AWS CloudWatch Alarms:** Metric filters on `audit_logs/` JSONL and container stdout for `HTTP 413`, `HTTP 401`, `RAM_WATCHDOG_MB`, `wal_checkpoint`, and `HMAC` errors; route to SNS -> PagerDuty / Slack.
- **Severity Routing:**
  - **P1 (Page PagerDuty + Slack `#veritas-incidents`):** HMAC verification failure, 5xx `> 0.1%`, `/v1/health` down, `RAM_WATCHDOG_MB` (`1750MB`) OOM loop.
  - **P2 (Slack `#veritas-alerts`):** Fallback cascade `> 2.0%`, token/cost breaker `>= 80%`, HTTP 401 spike `> 5/min`, `audit_logs/` `> 400MB`, WAL `> 50MB`.

### 7.2 Incident Runbooks
1. **High Memory / `RAM_WATCHDOG_MB` (`1750MB`) Triggered:**
   - Verify active SSE connections via `GET /v1/health` (`active_sse_streams`).
   - Confirm fallback cascade switched cleanly to `secondary`/`tertiary` without container OOMKill (`Exit Code 137`).
   - If sustained, scale replicas or reduce `containerConcurrency` in [`deploy/serverless-container.yaml`](../deploy/serverless-container.yaml).
2. **SQLite WAL Growth (`> 50MB`) or `FileLock` Contention:**
   - Check for stuck readers/writers holding `veritas_ledger.db.lock` (`FILELOCK_TIMEOUT_SEC = 10.0`).
   - Verify filesystem supports POSIX `fcntl` advisory locks (see [`docs/EPHEMERAL_LEDGER_ARCHITECTURE.md`](EPHEMERAL_LEDGER_ARCHITECTURE.md)).
   - Trigger graceful restart (`SIGTERM`) to execute `wal_checkpoint_truncate` safely.
3. **Token / Cost Circuit Breaker Tripped (`500_000` tokens or `\$10.00/day`):**
   - Inspect `LedgerMetricsSnapshot.engine_counts` to confirm `tertiary` deterministic heuristics are serving traffic at `\$0.00` API cost.
   - Audit recent `audit-YYYY-MM-DD.jsonl` entries for abnormal claim batch sizes or retry storms before resetting/raising budget limits.
4. **HMAC Signature Failure (P1 Security Incident):**
   - Quarantine affected `plan_id` immediately; do not replay.
   - Verify `PLAN_SIGNING_SECRET` / `VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET` consistency across Secret Manager and running pods.
   - Execute rollback runbook in [`docs/Cloud_Deployment_Guide.md`](Cloud_Deployment_Guide.md) if secret rotation or binary tampering is suspected.
