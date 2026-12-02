# Ephemeral Ledger Architecture Guide (`docs/EPHEMERAL_LEDGER_ARCHITECTURE.md`)

> **Scope:** Architectural guidance for operating `veritas-claims-rag-mcp` across ephemeral and serverless container runtimes (AWS Fargate / App Runner, Azure Container Apps, Google Cloud Run, Kubernetes / Knative) while preserving SQLite WAL durability, JSONL audit log quotas, and `read_only: true` root filesystem isolation.

---

## 1. Storage Layout & Container Mount Contract

All container deployments (`Dockerfile`, `Dockerfile.serverless`, `docker-compose.prod.yml`, `deploy/serverless-container.yaml`) execute as non-root `sentinel:sentinel` (`UID 10001`, `GID 10001`) with a `read_only: true` root filesystem and a `2048MB` memory ceiling:

| Container Path | Environment Variable | Purpose | Persistence Requirement |
| :--- | :--- | :--- | :--- |
| `/app/data/veritas_ledger.db` | `DB_PATH` | SQLite WAL ledger (`veritas_ledger.db`, `-wal`, `-shm`) + `FileLock` sidecar | **Persistent Block / Synchronized Volume** |
| `/app/audit_logs` | `AUDIT_LOG_DIR` | Daily rotated JSONL logs (`audit-YYYY-MM-DD.jsonl`) | **Persistent Volume / Log Shipper** |
| `/tmp` | `TMPDIR` | Ephemeral scratch & Python temp files | `tmpfs` / `emptyDir` (`64Mi`, `noexec,nosuid`) |

---

## 2. Ephemeral Storage Risks in Serverless Runtimes

Serverless container platforms (Cloud Run, Azure Container Apps, AWS Fargate) provision an **ephemeral copy-on-write root filesystem** that is destroyed on:
1. **Scale-to-Zero (`minScale: 0`):** Idle instances are terminated and any unmounted `/app/data` or `/app/audit_logs` writes are permanently lost.
2. **Container Recycling / Revision Rollout:** Rolling deployments or OOM/healthcheck restarts discard local container state.
3. **Read-Only Root Enforcement:** With `readOnlyRootFilesystem: true`, writing to unmounted `/app/data` or `/app/audit_logs` fails immediately with `EROFS` (`Read-only file system`).

---

## 3. SQLite WAL Mode & Filesystem Compatibility

`veritas_claims_rag_mcp` uses SQLite in Write-Ahead Logging (`PRAGMA journal_mode=WAL;`) paired with `filelock.FileLock` for cross-process write serialization and MVCC non-blocking reads.

- **Recommended (Block Storage / Local NVMe):** AWS EBS (`gp3`), Azure Managed Disks, Google Persistent Disk (`pd-ssd`), or host bind-mounts (`./data:/app/data:rw`). Supports POSIX `fcntl` advisory locks and shared memory (`-shm`) required by WAL mode.
- **Caution with Network Filesystems (AWS EFS / Azure Files / NFS):** Multi-node NFS mounts do **not** guarantee atomic `mmap` coherence for SQLite `-shm` files across concurrent writers. If using network storage:
  - Pin the service to **single-writer** (`maxScale: "1"` or `--workers 1`), **or**
  - Use a local ephemeral `/app/data` volume backed by continuous WAL replication (see Section 4).

---

## 4. Persistent Volume Synchronization Patterns

### Pattern A: Stateful Single-Instance Block Volume (Standard Enterprise Cloud)
Used by `docker-compose.prod.yml` and single-replica Kubernetes `Deployment` / `StatefulSet`:
- Mount `./data:/app/data:rw` and `./audit_logs:/app/audit_logs:rw` with `chown 10001:10001`.
- On `SIGTERM`, `server_sse.py` drains active requests and checkpoints the WAL (`PRAGMA wal_checkpoint(TRUNCATE);`) so `-wal` frames are flushed into `veritas_ledger.db` before the container exits.

### Pattern B: Serverless Scale-to-Zero with Continuous WAL Replication (Litestream / Object Store)
When running `deploy/serverless-container.yaml` with `minScale: 0` or `maxScale > 1`:
1. **Startup Restore:** An init/entrypoint step restores `/app/data/veritas_ledger.db` from durable object storage (S3 / GCS / Azure Blob) if missing.
2. **Continuous WAL Sync:** A sidecar or wrapper process streams SQLite WAL segments to object storage every 1–5 seconds.
3. **Graceful Drain (`SIGTERM`):** Before scale-to-zero termination, execute a final `PRAGMA wal_checkpoint(TRUNCATE);` and flush pending WAL/JSONL segments to object storage.
4. **JSONL Audit Log Shipping:** Ship `audit-YYYY-MM-DD.jsonl` files to centralized immutable storage (CloudWatch / Azure Monitor / GCS / SIEM) in addition to local rotation quotas.

---

## 5. Audit Log Rotation & Disk Quota Enforcement

To prevent disk exhaustion on constrained cloud volumes (e.g., 8GB–20GB root/PVC allocations), `AUDIT_LOG_DIR` enforces:
- **Daily Rotation:** `audit-YYYY-MM-DD.jsonl`
- **Per-File Ceiling:** `50MB`
- **Retention Window:** `AUDIT_LOG_MAX_RETENTION_DAYS=30`
- **Cumulative Storage Cap:** `AUDIT_LOG_MAX_SIZE_MB=500`

All file reads/writes in the ledger and rotator explicitly specify `encoding="utf-8"` to ensure deterministic cross-platform behavior across Windows development hosts and Linux `python:3.13-slim` containers.
