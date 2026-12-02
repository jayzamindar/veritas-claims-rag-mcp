"""Thread-safe in-memory claims adjudication and FinOps metrics ledger."""

from __future__ import annotations

import threading

from pydantic import BaseModel, ConfigDict, Field

from veritas_claims_rag_mcp.models.adjudication import AdjudicationPlan
from veritas_claims_rag_mcp.models.enums import EngineSource


class LedgerMetricsSnapshot(BaseModel):
    """Immutable snapshot of in-memory claims adjudication metrics."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    total_batches_processed: int = Field(ge=0)
    claims_adjudicated: int = Field(ge=0)
    quarantined_count: int = Field(ge=0)
    cumulative_claimed_usd: float = Field(ge=0.0)
    cumulative_net_payout_usd: float = Field(ge=0.0)
    cumulative_savings_realized_usd: float = Field(ge=0.0)
    tier_counts: dict[str, int] = Field(default_factory=dict)
    action_counts: dict[str, int] = Field(default_factory=dict)
    engine_counts: dict[str, int] = Field(default_factory=dict)


class InMemoryClaimsLedger:
    """Thread-safe accumulator for claims adjudication, risk tier, and payout metrics."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._total_batches_processed: int = 0
        self._claims_adjudicated: int = 0
        self._quarantined_count: int = 0
        self._cumulative_claimed_usd: float = 0.0
        self._cumulative_net_payout_usd: float = 0.0
        self._cumulative_savings_realized_usd: float = 0.0
        self._tier_counts: dict[str, int] = {}
        self._action_counts: dict[str, int] = {}
        self._engine_counts: dict[str, int] = {}

    def record_adjudication(
        self,
        plan: AdjudicationPlan,
        engine_used: EngineSource = "tertiary",
        batches: int = 1,
    ) -> None:
        """Accumulate metrics for a newly adjudicated plan in a thread-safe manner."""
        if batches < 0:
            raise ValueError("batches must be non-negative.")

        payout = plan.execution_payload.payout_calculation
        claimed = float(payout.claimed_amount_usd)
        net_payout = float(payout.net_payout_usd)
        if plan.action_type in {
            "DENY_POLICY_EXCLUSION",
            "REFER_SIU_FRAUD_INVESTIGATION",
            "QUARANTINE_CLAIM",
        }:
            savings = claimed
        else:
            savings = max(0.0, claimed - net_payout)

        with self._lock:
            self._total_batches_processed += batches
            self._claims_adjudicated += 1
            if plan.quarantined:
                self._quarantined_count += 1
            self._cumulative_claimed_usd = round(self._cumulative_claimed_usd + claimed, 2)
            self._cumulative_net_payout_usd = round(self._cumulative_net_payout_usd + net_payout, 2)
            self._cumulative_savings_realized_usd = round(
                self._cumulative_savings_realized_usd + savings, 2
            )
            self._tier_counts[plan.tier] = self._tier_counts.get(plan.tier, 0) + 1
            self._action_counts[plan.action_type] = self._action_counts.get(plan.action_type, 0) + 1
            self._engine_counts[engine_used] = self._engine_counts.get(engine_used, 0) + 1

    def snapshot(self) -> LedgerMetricsSnapshot:
        """Return an immutable point-in-time snapshot of all accumulated metrics."""
        with self._lock:
            return LedgerMetricsSnapshot(
                total_batches_processed=self._total_batches_processed,
                claims_adjudicated=self._claims_adjudicated,
                quarantined_count=self._quarantined_count,
                cumulative_claimed_usd=self._cumulative_claimed_usd,
                cumulative_net_payout_usd=self._cumulative_net_payout_usd,
                cumulative_savings_realized_usd=self._cumulative_savings_realized_usd,
                tier_counts=dict(self._tier_counts),
                action_counts=dict(self._action_counts),
                engine_counts=dict(self._engine_counts),
            )

    def reset(self) -> None:
        """Reset all in-memory counters to zero."""
        with self._lock:
            self._total_batches_processed = 0
            self._claims_adjudicated = 0
            self._quarantined_count = 0
            self._cumulative_claimed_usd = 0.0
            self._cumulative_net_payout_usd = 0.0
            self._cumulative_savings_realized_usd = 0.0
            self._tier_counts.clear()
            self._action_counts.clear()
            self._engine_counts.clear()
