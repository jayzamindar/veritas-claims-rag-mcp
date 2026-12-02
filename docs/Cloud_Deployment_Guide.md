# Standard Enterprise Cloud Deployment Guide (`docs/Cloud_Deployment_Guide.md`)

**Project:** Veritas Claims RAG & MCP Adjudication Engine (`veritas-claims-rag-mcp`)
**Target Profile:** Standard Enterprise Cloud (AWS / Azure / Kubernetes / Docker Compose Prod)
**Runtime Baseline:** `python:3.13-slim`, non-root `sentinel:sentinel` (`UID 10001`, `GID 10001`), `read_only: true` root filesystem, `2048MB` (`2048Mi`) memory ceiling.

---

## 1. Architecture & Runtime Contract

`veritas-claims-rag-mcp` is packaged as a multi-stage container in [`Dockerfile`](../Dockerfile) exposing Uvicorn on port `8080`:

```text
uvicorn veritas_claims_rag_mcp.mcp.server_sse:create_app --factory --host 0.0.0.0 --port 8080
```

### 1.1 Transport Endpoints & Health Probes
| Endpoint | Root Alias | Auth Required | Purpose |
| :--- | :--- | :--- | :--- |
| `/v1/health` | `/health` | No | Liveness & startup probe (`Dockerfile` `HEALTHCHECK` and `deploy/serverless-container.yaml` probes) |
| `/v1/ready` | `/ready` | No | Readiness probe verifying application initialization |
| `/v1/sse` | `/sse` | Yes (`MCP_API_KEY`) | Server-Sent Events MCP stream (`protocolVersion: "2024-11-05"`) |
| `/v1/messages` | `/messages` | Yes (`MCP_API_KEY`) | JSON-RPC 2.0 message endpoint (`10MB` / `10,485,760` byte body limit) |

- **Authentication:** `Authorization: Bearer <key>`, `X-API-Key: <key>`, or `?apiKey=<key>` verified in constant time via `hmac.compare_digest()`. Access logs mask `?apiKey=***` via `SensitiveQueryParamFilter`.
- **CLI Entrypoint:** `veritas-claims-rag-mcp` supports `adjudicate`, `ingest`, and `run-mcp` (with `--dry-run` support).

### 1.2 Persistent Storage & Ephemeral Mounts
Refer to [`docs/EPHEMERAL_LEDGER_ARCHITECTURE.md`](EPHEMERAL_LEDGER_ARCHITECTURE.md) for full SQLite WAL and filesystem compatibility details:

| Container Path | Env Var | Mount Type | Purpose |
| :--- | :--- | :--- | :--- |
| `/app/data` | `DB_PATH=/app/data/veritas_ledger.db` | Persistent Block / PVC (`chown 10001:10001`) | SQLite WAL ledger (`veritas_ledger.db`, `-wal`, `-shm`) + `FileLock` sidecar |
| `/app/audit_logs` | `AUDIT_LOG_DIR=/app/audit_logs` | Persistent Volume / Log Shipper | Daily rotated JSONL logs (`audit-YYYY-MM-DD.jsonl`, `50MB` file cap, `30` days, `500MB` max) |
| `/tmp` | `TMPDIR` | `tmpfs` / `emptyDir` (`64Mi`, `noexec,nosuid`) | Ephemeral scratch under `readOnlyRootFilesystem: true` |

---

## 2. Fail-Closed Secrets Management

When `ENVIRONMENT=production` (or `REQUIRE_AUTH=true`), startup fails closed with `RuntimeError` (or HTTP `401` on auth) if any required secret is unset, empty, or left at a default value:

| Secret Variable | Purpose | Injection Mechanism |
| :--- | :--- | :--- |
| `PLAN_SIGNING_SECRET` | HMAC-SHA256 signing & verification of adjudication plans (`<= 300s` TTL) | Secret Manager / K8s `secretKeyRef` |
| `VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET` | Webhook callback HMAC-SHA256 verification | Secret Manager / K8s `secretKeyRef` |
| `MCP_API_KEY` | Timing-safe HTTP/SSE transport authentication | Secret Manager / K8s `secretKeyRef` |

Non-secret production environment variables (matching `deploy/serverless-container.yaml`):
- `ENVIRONMENT=production`
- `REQUIRE_AUTH=true`
- `DB_PATH=/app/data/veritas_ledger.db`
- `AUDIT_LOG_DIR=/app/audit_logs`
- `AUDIT_LOG_MAX_RETENTION_DAYS=30`
- `AUDIT_LOG_MAX_SIZE_MB=500`
- `GEMINI_MODEL_NAME=gemini-3.8-flash-high`

---

## 3. IAM Least-Privilege Policies

### 3.1 AWS (ECS / EKS / Fargate)
Grant the task/pod execution role read-only access **only** to the three Veritas secret ARNs and optional S3 WAL backup prefix:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadVeritasSecrets",
      "Effect": "Allow",
      "Action": [
        "secretsmanager:GetSecretValue",
        "secretsmanager:DescribeSecret"
      ],
      "Resource": [
        "arn:aws:secretsmanager:<region>:<account-id>:secret:veritas-claims/*"
      ]
    },
    {
      "Sid": "KmsDecryptSecrets",
      "Effect": "Allow",
      "Action": ["kms:Decrypt"],
      "Resource": ["arn:aws:kms:<region>:<account-id>:key/<kms-key-id>"],
      "Condition": {
        "StringEquals": {
          "kms:ViaService": "secretsmanager.<region>.amazonaws.com"
        }
      }
    }
  ]
}
```

### 3.2 Azure (AKS / Container Apps)
Bind a User-Assigned Managed Identity to the workload with:
- **Azure Key Vault:** `Key Vault Secrets User` scoped to the `veritas-claims` vault only.
- **Azure Container Registry:** `AcrPull` scoped to the target registry.
- **Storage (if using Azure Disks):** `Storage Blob Data Contributor` scoped strictly to the WAL backup container (never subscription-wide).

### 3.3 Kubernetes RBAC & Pod Security
Enforce `runAsNonRoot: true`, `runAsUser: 10001`, `runAsGroup: 10001`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, and `capabilities.drop: ["ALL"]` as declared in [`deploy/serverless-container.yaml`](../deploy/serverless-container.yaml):

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: veritas-claims-sa
  namespace: veritas-prod
automountServiceAccountToken: false
```

Create the Kubernetes `Secret` (`veritas-claims-secrets`) via External Secrets Operator or sealed secrets, never in plain Git manifests:

```bash
kubectl create secret generic veritas-claims-secrets \
  --namespace veritas-prod \
  --from-literal=PLAN_SIGNING_SECRET="<generated-32-byte-hex>" \
  --from-literal=VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET="<generated-32-byte-hex>" \
  --from-literal=MCP_API_KEY="<generated-32-byte-hex>"
```

---

## 4. Container Build & Deployment Pipelines

### 4.1 Turnkey Docker Compose Production Deploy (EC2 / Azure VM / Single-Node)
Use [`deploy/veritas-claims-rag-mcp-deploy.sh`](../deploy/veritas-claims-rag-mcp-deploy.sh), which enforces secret checks, creates `data/` and `audit_logs/` for `UID 10001`, validates `docker-compose.prod.yml`, and polls `http://127.0.0.1:8080/health`:

```bash
export PLAN_SIGNING_SECRET="<strong-secret>"
export VERITAS_CLAIMS_RAG_MCP_WEBHOOK_SECRET="<strong-secret>"
export MCP_API_KEY="<strong-secret>"

# 1. Dry-run inspection (safe without Docker daemon)
bash deploy/veritas-claims-rag-mcp-deploy.sh --dry-run

# 2. Validate compose config and secrets only
bash deploy/veritas-claims-rag-mcp-deploy.sh --validate

# 3. Build and start detached production stack
bash deploy/veritas-claims-rag-mcp-deploy.sh
```

Supported script flags: `--dry-run`, `--validate`, `--no-build`, `--foreground`, `-h`/`--help`.

### 4.2 Kubernetes / Knative Serverless Container Deploy
Apply [`deploy/serverless-container.yaml`](../deploy/serverless-container.yaml) after provisioning `veritas-claims-data-pvc`, `veritas-claims-audit-pvc`, and `veritas-claims-secrets`:

```bash
kubectl apply -f deploy/serverless-container.yaml -n veritas-prod
kubectl wait --for=condition=Ready ksvc/veritas-claims-rag-mcp -n veritas-prod --timeout=120s
```

Key Knative/Kubernetes controls in `deploy/serverless-container.yaml`:
- `autoscaling.knative.dev/minScale: "0"`, `maxScale: "10"`, `target: "20"`, `containerConcurrency: 20`, `timeoutSeconds: 300`
- `resources.limits.memory: 2048Mi`, `cpu: "2"`; `resources.requests.memory: 512Mi`, `cpu: "500m"`
- `startupProbe` and `livenessProbe` targeting `GET /health` on port `8080`

### 4.3 Turnkey Multi-Cloud Manifests (AWS ECS Fargate, Azure Container Apps, Google Cloud Run)
All three managed-cloud manifests enforce `veritas-claims-rag-mcp:latest`, non-root `UID 10001`, `readOnlyRootFilesystem: true`, `2048MB` (`2048Mi`) memory limit, `/v1/health` probe, and secret-store references (no plaintext secrets):

| Cloud Provider | Manifest | Secret Store & Probe |
| :--- | :--- | :--- |
| **AWS ECS Fargate** | [`deploy/aws-ecs-task-definition.json`](../deploy/aws-ecs-task-definition.json) | AWS Secrets Manager ARNs + `/v1/health` `healthCheck` |
| **Azure Container Apps** | [`deploy/azure-container-app.yaml`](../deploy/azure-container-app.yaml) | User-Assigned Managed Identity + Key Vault `keyVaultUrl` + `/v1/health` probes |
| **Google Cloud Run** | [`deploy/gcp-cloud-run.yaml`](../deploy/gcp-cloud-run.yaml) | GCP Secret Manager `secretKeyRef` + `/v1/health` `startupProbe`/`livenessProbe` |

---

## 5. GitHub Actions OIDC CI/CD Pipeline

The repository CI workflow [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs on `push` and `pull_request` to `main`/`master` with `permissions: contents: read`:
1. **Matrix:** Python `3.13` (blocking) and `3.14` (`continue-on-error: true`).
2. **Reproducible Environment:** `uv sync --frozen --extra dev` against `uv.lock`.
3. **Static & Type Gates:** `ruff check .`, `ruff format --check .`, `mypy src tests`.
4. **Test & Coverage Gate:** `pytest -q --tb=short --cov=src/veritas_claims_rag_mcp --cov-report=term:skip-covered --cov-fail-under=90`.
5. **Supply Chain & Secret Gates (Python 3.13):** `pip-audit`, PEP 639-aware license compliance audit, and scoped secret scan (`0` findings).

### 5.1 OIDC Cloud Federation (CD Extension)
When extending CI to push container images or deploy to AWS/Azure without long-lived static cloud credentials:
- Set job-level `permissions: { id-token: write, contents: read }`.
- **AWS:** Use `aws-actions/configure-aws-credentials` with `role-to-assume` bound via IAM OIDC trust policy to `repo:<org>/veritas-claims-rag-mcp:ref:refs/heads/main`.
- **Azure:** Use `azure/login` with federated identity credentials (`client-id`, `tenant-id`, `subscription-id`) scoped to the target resource group.
- **GHCR:** Use `GITHUB_TOKEN` (`packages: write`) to push signed immutable digests (`ghcr.io/veritas-claims/veritas-claims-rag-mcp:<git-sha>`).

---

## 6. Rollback Runbooks

### 6.1 Docker Compose Rollback
```bash
# 1. Gracefully stop current container (triggers SIGTERM WAL checkpoint)
docker compose -f docker-compose.prod.yml down --timeout 30

# 2. Re-deploy previous known-good image tag without rebuilding
docker tag ghcr.io/veritas-claims/veritas-claims-rag-mcp:<previous-sha> veritas-claims-rag-mcp:latest
bash deploy/veritas-claims-rag-mcp-deploy.sh --no-build

# 3. Verify health and readiness
curl -fsS http://127.0.0.1:8080/v1/health
curl -fsS http://127.0.0.1:8080/v1/ready
```

### 6.2 Kubernetes / Knative Revision Rollback
```bash
# List recent revisions
kubectl get revisions -n veritas-prod -l serving.knative.dev/service=veritas-claims-rag-mcp

# Shift 100% traffic back to previous healthy revision
kubectl patch ksvc veritas-claims-rag-mcp -n veritas-prod --type merge -p '
{
  "spec": {
    "traffic": [
      {"revisionName": "<previous-healthy-revision>", "percent": 100}
    ]
  }
}'
```

### 6.3 SQLite WAL Backup & Point-in-Time Restore
1. Confirm no writer holds `veritas_ledger.db.lock` (stop container or scale replicas to `0`).
2. Restore `veritas_ledger.db` (and remove stale `-wal` / `-shm` sidecars if restoring from a clean checkpointed snapshot).
3. Ensure ownership remains `10001:10001` (`chown 10001:10001 /app/data/veritas_ledger.db`) before restarting the pod/container.
