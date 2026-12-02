"""Unit and concurrency tests for Phase 6 observability, metrics, JSONL rotation, and SQLite WAL."""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from filelock import FileLock

from veritas_claims_rag_mcp.ledger import (
    AuditLedgerStore,
    InMemoryClaimsLedger,
    JsonlAuditRotator,
)
from veritas_claims_rag_mcp.models.adjudication import (
    AdjudicationPlan,
    ExecutionPayload,
    PayoutCalculation,
    RollbackPlan,
)
from veritas_claims_rag_mcp.models.enums import ActionType, TrafficLightTier
from veritas_claims_rag_mcp.observability import (
    ObservabilityManager,
    async_trace_span,
    get_observability_manager,
    shutdown_observability,
    trace_span,
)

TEST_SIGNING_SECRET = "test-signing-secret-phase6-32bytes!"  # pragma: allowlist secret


def _make_plan(
    plan_id: str,
    claim_id: str = "CLM-PHASE6-001",
    action_type: ActionType = "APPROVE_STANDARD_PAYOUT",
    tier: TrafficLightTier = "GREEN",
    risk_score: int = 1,
    claimed_amount_usd: float = 1500.0,
    net_payout_usd: float = 1000.0,
    quarantined: bool = False,
) -> AdjudicationPlan:
    now = datetime.now(UTC)
    tier_color_map: dict[TrafficLightTier, str] = {
        "GREEN": "#1b5e20",
        "YELLOW": "#b26a00",
        "RED": "#c62828",
        "QUARANTINE": "#4a0007",
    }
    return AdjudicationPlan(
        plan_id=plan_id,
        claim_id=claim_id,
        action_type=action_type,
        risk_score=risk_score,
        tier=tier,
        tier_color=tier_color_map[tier],
        quarantined=quarantined,
        quarantine_reason="MISSING_MANDATORY_ROLLBACK" if quarantined else None,
        issued_at=now,
        expires_at=now + timedelta(seconds=120),
        execution_payload=ExecutionPayload(
            payout_calculation=PayoutCalculation(
                claimed_amount_usd=claimed_amount_usd,
                coverage_limit_usd=5000.0,
                deductible_usd=500.0,
                coinsurance_pct=1.0,
                net_payout_usd=net_payout_usd,
            ),
            adjudication_notice=f"Deterministic adjudication notice for {claim_id}.",
            pii_redaction_summary={"ssn": 0},
            clause_citations=(),
            rollback=RollbackPlan(
                action_type=action_type,
                escalation_target="Senior Claims Adjuster",
                steps=("Hold disbursement", "Notify supervisor"),
                sla_hours=24,
            ),
        ),
    )


@pytest.fixture
def otel_manager() -> Iterator[ObservabilityManager]:
    """Provide an isolated ObservabilityManager with explicit .shutdown() teardown."""
    manager = ObservabilityManager(service_name="veritas-phase6-test")
    try:
        yield manager
    finally:
        manager.shutdown()
        shutdown_observability()


def test_in_memory_claims_ledger_thread_safety_and_reset() -> None:
    """Verify thread-safe accumulation across concurrent worker threads and reset()."""
    ledger = InMemoryClaimsLedger()

    def _worker(idx: int) -> None:
        if idx % 2 == 0:
            plan = _make_plan(
                plan_id=f"plan-mem-{idx}",
                action_type="APPROVE_STANDARD_PAYOUT",
                tier="GREEN",
                risk_score=1,
                claimed_amount_usd=1500.0,
                net_payout_usd=1000.0,
            )
            ledger.record_adjudication(plan, engine_used="primary")
        else:
            plan = _make_plan(
                plan_id=f"plan-mem-{idx}",
                action_type="REFER_SIU_FRAUD_INVESTIGATION",
                tier="RED",
                risk_score=4,
                claimed_amount_usd=2000.0,
                net_payout_usd=0.0,
                quarantined=True,
            )
            ledger.record_adjudication(plan, engine_used="tertiary")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_worker, range(40)))

    snap = ledger.snapshot()
    assert snap.total_batches_processed == 40
    assert snap.claims_adjudicated == 40
    assert snap.quarantined_count == 20
    assert snap.cumulative_claimed_usd == pytest.approx(70000.0)
    assert snap.cumulative_net_payout_usd == pytest.approx(20000.0)
    assert snap.cumulative_savings_realized_usd == pytest.approx(50000.0)
    assert snap.tier_counts == {"GREEN": 20, "RED": 20}
    assert snap.engine_counts == {"primary": 20, "tertiary": 20}

    with pytest.raises(ValueError, match="non-negative"):
        ledger.record_adjudication(_make_plan("plan-neg"), batches=-1)

    ledger.reset()
    empty = ledger.snapshot()
    assert empty.claims_adjudicated == 0
    assert empty.cumulative_claimed_usd == 0.0


def test_jsonl_rotator_daily_ceiling_and_retention_pruning(tmp_path: Path) -> None:
    """Verify audit-YYYY-MM-DD.jsonl rotation, 50MB/custom cap, age & total size pruning."""
    log_dir = tmp_path / "audit_logs"
    rotator = JsonlAuditRotator(
        log_dir=log_dir,
        max_file_size_bytes=120,
        max_retention_days=30,
        max_total_size_bytes=300,
    )
    now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

    # Create an expired log file (> 30 days old)
    old_file = log_dir / "audit-2026-10-01.jsonl"
    old_file.write_text('{"event":"expired-unicode-café"}\n', encoding="utf-8")

    # Write multiple lines to force per-file rotation on the active date
    written_paths: list[Path] = []
    for idx in range(5):
        p = rotator.write_line(
            f'{{"event_id":"evt-{idx}","note":"résumé-{idx}-{"x" * 40}"}}',
            now_utc=now,
        )
        written_paths.append(p)

    assert not old_file.exists()
    assert (log_dir / "audit-2026-12-02.jsonl").exists()
    assert any(p.name.startswith("audit-2026-12-02.") for p in written_paths)

    remaining_files = rotator.list_audit_files()
    total_size = sum(f.stat().st_size for f in remaining_files)
    assert total_size <= 300 or len(remaining_files) == 1

    with pytest.raises(ValueError):
        JsonlAuditRotator(log_dir=log_dir, max_file_size_bytes=0)


def test_sqlite_schema_migration_v1_to_v2_and_fail_closed(tmp_path: Path) -> None:
    """Verify PRAGMA user_version idempotent migration from v1 to v2 and fail-closed secret."""
    with pytest.raises(RuntimeError, match="non-empty signing_secret"):
        AuditLedgerStore(tmp_path / "bad.db", tmp_path / "logs", signing_secret="   ")

    db_path = tmp_path / "migrate.db"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE adjudication_plans (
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
            CREATE TABLE audit_events (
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
        conn.commit()
    finally:
        conn.close()

    store = AuditLedgerStore(
        db_path=db_path,
        audit_log_dir=tmp_path / "logs",
        signing_secret=TEST_SIGNING_SECRET,
    )
    assert store.get_schema_version() == 2
    store.close()


def test_mvcc_read_bypass_and_wal_checkpointing(tmp_path: Path) -> None:
    """Verify MVCC reads bypass FileLock and WAL auto-truncates above threshold."""
    db_path = tmp_path / "mvcc.db"
    store = AuditLedgerStore(
        db_path=db_path,
        audit_log_dir=tmp_path / "logs",
        signing_secret=TEST_SIGNING_SECRET,
        filelock_timeout_sec=0.5,
        wal_checkpoint_threshold_bytes=1,
    )

    # Per-operation FileLock must return distinct instances
    lock_a = store._acquire_write_lock()
    lock_b = store._acquire_write_lock()
    assert lock_a is not lock_b

    plan = _make_plan("plan-mvcc-1")
    store.record_plan(plan, engine_used="tertiary")

    # Threshold=1 byte triggers automatic TRUNCATE checkpoint after write
    assert store.wal_size_bytes() == 0

    # Hold the write FileLock externally; MVCC reads must still succeed immediately!
    external_lock = FileLock(f"{db_path}.lock", timeout=0.5)
    with external_lock:
        loaded = store.get_plan_by_id("plan-mvcc-1")
        assert loaded is not None and loaded.plan_id == "plan-mvcc-1"
        assert store.get_schema_version() == 2
        assert len(store.list_events(limit=10)) == 1

    busy, _, _ = store.checkpoint("PASSIVE")
    assert busy == 0
    with pytest.raises(ValueError, match="Unsupported checkpoint mode"):
        store.checkpoint("INVALID")  # type: ignore[arg-type]
    store.close()


@pytest.mark.asyncio
async def test_async_offloading_and_idempotency(tmp_path: Path) -> None:
    """Verify asyncio.to_thread() write offloading, idempotency, and async checkpoint/close."""
    store = AuditLedgerStore(
        db_path=tmp_path / "async.db",
        audit_log_dir=tmp_path / "logs",
        signing_secret=TEST_SIGNING_SECRET,
    )
    plans = [_make_plan(f"plan-async-{i}") for i in range(6)]
    results = await asyncio.gather(*(store.record_plan_async(p) for p in plans))
    assert len(results) == 6
    assert store.metrics.snapshot().claims_adjudicated == 6

    # Re-recording an existing plan_id must be idempotent and not increment metrics
    duplicate = await store.record_plan_async(plans[0])
    assert duplicate.plan_signature == results[0].plan_signature
    assert store.metrics.snapshot().claims_adjudicated == 6

    busy, _, _ = await store.checkpoint_async("PASSIVE")
    assert busy == 0
    await store.close_async()


def test_opentelemetry_trace_span_metrics_and_shutdown(
    otel_manager: ObservabilityManager,
) -> None:
    """Verify trace_span, error recording, adjudication telemetry, and clean .shutdown()."""
    with otel_manager.trace_span("test.ok", {"claim_id": "CLM-1"}) as span:
        assert span.is_recording()

    with pytest.raises(RuntimeError, match="boom"):
        with otel_manager.trace_span("test.fail"):
            raise RuntimeError("boom")

    otel_manager.record_adjudication_telemetry(
        action_type="APPROVE_STANDARD_PAYOUT",
        tier="GREEN",
        engine_used="tertiary",
        quarantined=False,
        duration_ms=4.2,
    )

    finished_spans = otel_manager.span_exporter.get_finished_spans()
    assert [s.name for s in finished_spans] == ["test.ok", "test.fail"]

    metrics_data = otel_manager.metric_reader.get_metrics_data()
    assert metrics_data is not None

    # Module-level helper functions also shut down cleanly
    with trace_span("module.span"):
        assert get_observability_manager() is not None
    shutdown_observability()


@pytest.mark.asyncio
async def test_opentelemetry_async_trace_span(otel_manager: ObservabilityManager) -> None:
    """Verify async_trace_span records spans and propagates exceptions cleanly."""
    async with otel_manager.async_trace_span("async.ok", {"step": 1}) as span:
        assert span.is_recording()

    async with async_trace_span("module.async.ok") as mod_span:
        assert mod_span.is_recording()

    with pytest.raises(ValueError, match="bad-async"):
        async with otel_manager.async_trace_span("async.fail"):
            raise ValueError("bad-async")
