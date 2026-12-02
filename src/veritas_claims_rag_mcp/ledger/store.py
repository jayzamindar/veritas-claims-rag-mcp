"""Thread-safe SQLite WAL audit ledger with write-only FileLock, HMAC signing, and MVCC reads."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from filelock import FileLock

from veritas_claims_rag_mcp.ledger.metrics import InMemoryClaimsLedger
from veritas_claims_rag_mcp.ledger.rotator import JsonlAuditRotator
from veritas_claims_rag_mcp.models.adjudication import AdjudicationPlan
from veritas_claims_rag_mcp.models.audit import AuditEvent
from veritas_claims_rag_mcp.models.enums import EngineSource
from veritas_claims_rag_mcp.observability import trace_span

CheckpointMode = Literal["PASSIVE", "TRUNCATE"]


def canonical_plan_json(plan: AdjudicationPlan) -> str:
    """Serialize AdjudicationPlan deterministically excluding plan_digest and plan_signature."""
    payload = plan.model_dump(mode="json", exclude={"plan_digest", "plan_signature"})
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sign_plan(plan: AdjudicationPlan, signing_secret: str) -> AdjudicationPlan:
    """Compute SHA-256 plan_digest and HMAC-SHA256 plan_signature over canonical JSON."""
    canonical_bytes = canonical_plan_json(plan).encode("utf-8")
    digest = hashlib.sha256(canonical_bytes).hexdigest()
    signature = hmac.new(
        signing_secret.encode("utf-8"),
        canonical_bytes,
        hashlib.sha256,
    ).hexdigest()
    return plan.model_copy(update={"plan_digest": digest, "plan_signature": signature})


def verify_plan_signature(
    plan: AdjudicationPlan,
    signing_secret: str,
    now_utc: datetime | None = None,
) -> bool:
    """Verify HMAC-SHA256 signature in constant time and check anti-replay expiration."""
    if not signing_secret.strip() or not plan.plan_digest or not plan.plan_signature:
        return False

    issued = plan.issued_at.astimezone(UTC)
    expires = plan.expires_at.astimezone(UTC)
    ttl_seconds = (expires - issued).total_seconds()
    if ttl_seconds <= 0 or ttl_seconds > 300:
        return False

    current = (now_utc or datetime.now(UTC)).astimezone(UTC)
    if current >= expires:
        return False

    canonical_bytes = canonical_plan_json(plan).encode("utf-8")
    expected_digest = hashlib.sha256(canonical_bytes).hexdigest()
    expected_sig = hmac.new(
        signing_secret.encode("utf-8"),
        canonical_bytes,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected_digest, plan.plan_digest) and hmac.compare_digest(
        expected_sig, plan.plan_signature
    )


class AuditLedgerStore:
    """SQLite WAL audit ledger with per-operation write FileLock and lock-free MVCC reads."""

    TARGET_SCHEMA_VERSION = 2

    def __init__(
        self,
        db_path: Path,
        audit_log_dir: Path,
        signing_secret: str,
        filelock_timeout_sec: float = 10.0,
        max_jsonl_file_bytes: int = 50 * 1024 * 1024,
        max_retention_days: int = 30,
        max_total_log_bytes: int = 500 * 1024 * 1024,
        wal_checkpoint_threshold_bytes: int = 50 * 1024 * 1024,
        metrics_ledger: InMemoryClaimsLedger | None = None,
    ) -> None:
        if not signing_secret.strip():
            raise RuntimeError("Fail-closed: AuditLedgerStore requires a non-empty signing_secret.")
        self._db_path = Path(db_path)
        self._audit_log_dir = Path(audit_log_dir)
        self._signing_secret = signing_secret
        self._filelock_timeout_sec = filelock_timeout_sec
        self._lock_path = Path(f"{self._db_path}.lock")
        self._wal_checkpoint_threshold_bytes = wal_checkpoint_threshold_bytes
        self.metrics = metrics_ledger or InMemoryClaimsLedger()
        self.rotator = JsonlAuditRotator(
            log_dir=self._audit_log_dir,
            max_file_size_bytes=max_jsonl_file_bytes,
            max_retention_days=max_retention_days,
            max_total_size_bytes=max_total_log_bytes,
        )

        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._audit_log_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _acquire_write_lock(self) -> FileLock:
        """Instantiate a per-operation FileLock to avoid cross-thread descriptor conflicts."""
        return FileLock(str(self._lock_path), timeout=self._filelock_timeout_sec)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn

    def _init_db(self) -> None:
        """Execute idempotent PRAGMA user_version schema migrations under write FileLock."""
        with self._acquire_write_lock():
            conn = self._connect()
            try:
                version = int(conn.execute("PRAGMA user_version;").fetchone()[0])
                if version < 1:
                    with conn:
                        conn.execute(
                            """
                            CREATE TABLE IF NOT EXISTS adjudication_plans (
                                plan_id TEXT PRIMARY KEY,
                                claim_id TEXT NOT NULL,
                                plan_digest TEXT NOT NULL,
                                plan_json TEXT NOT NULL,
                                created_at TEXT NOT NULL
                            )
                            """
                        )
                        conn.execute(
                            """
                            CREATE TABLE IF NOT EXISTS audit_events (
                                event_id TEXT PRIMARY KEY,
                                plan_id TEXT NOT NULL,
                                claim_id TEXT NOT NULL,
                                action_type TEXT NOT NULL,
                                tier TEXT NOT NULL,
                                risk_score INTEGER NOT NULL,
                                quarantined INTEGER NOT NULL,
                                engine_used TEXT NOT NULL,
                                plan_digest TEXT NOT NULL,
                                timestamp_utc TEXT NOT NULL,
                                event_json TEXT NOT NULL
                            )
                            """
                        )
                        conn.execute("PRAGMA user_version = 1;")
                        version = 1

                if version < 2:
                    with conn:
                        conn.execute(
                            """
                            CREATE INDEX IF NOT EXISTS idx_adjudication_plans_claim_id
                            ON adjudication_plans (claim_id)
                            """
                        )
                        conn.execute(
                            """
                            CREATE INDEX IF NOT EXISTS idx_audit_events_claim_id
                            ON audit_events (claim_id)
                            """
                        )
                        conn.execute(
                            """
                            CREATE INDEX IF NOT EXISTS idx_audit_events_timestamp_utc
                            ON audit_events (timestamp_utc DESC)
                            """
                        )
                        conn.execute("PRAGMA user_version = 2;")
            finally:
                conn.close()

    def wal_size_bytes(self) -> int:
        """Return current size of the SQLite WAL sidecar file in bytes."""
        wal_path = Path(f"{self._db_path}-wal")
        if not wal_path.exists():
            return 0
        return wal_path.stat().st_size

    def checkpoint(self, mode: CheckpointMode = "PASSIVE") -> tuple[int, int, int]:
        """Run PRAGMA wal_checkpoint(PASSIVE|TRUNCATE) under per-operation write FileLock."""
        if mode not in {"PASSIVE", "TRUNCATE"}:
            raise ValueError(f"Unsupported checkpoint mode: {mode}")
        with trace_span("ledger.wal_checkpoint", {"mode": mode}):
            with self._acquire_write_lock():
                conn = self._connect()
                try:
                    row = conn.execute(f"PRAGMA wal_checkpoint({mode});").fetchone()
                    if row is None:
                        return (0, 0, 0)
                    return (int(row[0]), int(row[1]), int(row[2]))
                finally:
                    conn.close()

    async def checkpoint_async(self, mode: CheckpointMode = "PASSIVE") -> tuple[int, int, int]:
        """Offload blocking WAL checkpoint to a worker thread."""
        return await asyncio.to_thread(self.checkpoint, mode)

    def record_plan(
        self,
        plan: AdjudicationPlan,
        engine_used: EngineSource = "tertiary",
        details: dict[str, str] | None = None,
    ) -> AdjudicationPlan:
        """Sign and persist an AdjudicationPlan idempotently under write-only FileLock."""
        with trace_span(
            "ledger.record_plan",
            {
                "plan_id": plan.plan_id,
                "claim_id": plan.claim_id,
                "action_type": plan.action_type,
                "tier": plan.tier,
            },
        ):
            signed = sign_plan(plan, self._signing_secret)
            with self._acquire_write_lock():
                conn = self._connect()
                try:
                    existing = conn.execute(
                        "SELECT plan_json FROM adjudication_plans WHERE plan_id = ?",
                        (signed.plan_id,),
                    ).fetchone()
                    if existing is not None:
                        return AdjudicationPlan.model_validate_json(str(existing["plan_json"]))

                    now_utc = datetime.now(UTC)
                    event = AuditEvent(
                        event_id=f"evt-{uuid4().hex}",
                        plan_id=signed.plan_id,
                        claim_id=signed.claim_id,
                        action_type=signed.action_type,
                        tier=signed.tier,
                        risk_score=signed.risk_score,
                        quarantined=signed.quarantined,
                        engine_used=engine_used,
                        plan_digest=signed.plan_digest,
                        timestamp_utc=now_utc,
                        details=details or {},
                    )

                    plan_json = signed.model_dump_json()
                    event_json = event.model_dump_json()

                    with conn:
                        conn.execute(
                            """
                            INSERT INTO adjudication_plans (
                                plan_id, claim_id, plan_digest, plan_json, created_at
                            ) VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                signed.plan_id,
                                signed.claim_id,
                                signed.plan_digest,
                                plan_json,
                                signed.issued_at.isoformat(),
                            ),
                        )
                        conn.execute(
                            """
                            INSERT INTO audit_events (
                                event_id, plan_id, claim_id, action_type, tier,
                                risk_score, quarantined, engine_used, plan_digest,
                                timestamp_utc, event_json
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                event.event_id,
                                event.plan_id,
                                event.claim_id,
                                event.action_type,
                                event.tier,
                                event.risk_score,
                                int(event.quarantined),
                                event.engine_used,
                                event.plan_digest,
                                event.timestamp_utc.isoformat(),
                                event_json,
                            ),
                        )

                    self.rotator.write_line(event_json, now_utc=now_utc)
                    self.metrics.record_adjudication(signed, engine_used=engine_used)
                finally:
                    conn.close()

            if self.wal_size_bytes() > self._wal_checkpoint_threshold_bytes:
                self.checkpoint("TRUNCATE")

            return signed

    async def record_plan_async(
        self,
        plan: AdjudicationPlan,
        engine_used: EngineSource = "tertiary",
        details: dict[str, str] | None = None,
    ) -> AdjudicationPlan:
        """Offload blocking FileLock/SQLite write to a worker thread."""
        return await asyncio.to_thread(self.record_plan, plan, engine_used, details)

    def get_schema_version(self) -> int:
        """Lock-free MVCC read of SQLite PRAGMA user_version."""
        conn = self._connect()
        try:
            return int(conn.execute("PRAGMA user_version;").fetchone()[0])
        finally:
            conn.close()

    def get_plan_by_id(self, plan_id: str) -> AdjudicationPlan | None:
        """Lock-free MVCC read of a signed AdjudicationPlan by plan_id."""
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT plan_json FROM adjudication_plans WHERE plan_id = ?",
                (plan_id,),
            ).fetchone()
            if row is None:
                return None
            return AdjudicationPlan.model_validate_json(str(row["plan_json"]))
        finally:
            conn.close()

    def list_events(self, limit: int = 50) -> list[AuditEvent]:
        """Lock-free MVCC read of recent AuditEvents."""
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT event_json FROM audit_events ORDER BY timestamp_utc DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [AuditEvent.model_validate_json(str(r["event_json"])) for r in rows]
        finally:
            conn.close()

    def close(self) -> None:
        """Run a truncate WAL checkpoint on shutdown."""
        self.checkpoint("TRUNCATE")

    async def close_async(self) -> None:
        """Offload shutdown truncate WAL checkpoint to a worker thread."""
        await self.checkpoint_async("TRUNCATE")
