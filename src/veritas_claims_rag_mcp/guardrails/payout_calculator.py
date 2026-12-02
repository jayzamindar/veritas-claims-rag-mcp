"""Deterministic insurance claims payout calculator."""

from __future__ import annotations

import math

from veritas_claims_rag_mcp.models.adjudication import PayoutCalculation


def calculate_payout(
    claimed_amount_usd: float,
    coverage_limit_usd: float,
    deductible_usd: float,
    coinsurance_pct: float = 1.0,
) -> PayoutCalculation:
    """Compute deterministic net payout: max(0.0, (min(claimed, limit) - deductible) * coins)."""
    if not all(
        math.isfinite(val)
        for val in (claimed_amount_usd, coverage_limit_usd, deductible_usd, coinsurance_pct)
    ):
        raise ValueError("All monetary and coinsurance inputs must be finite numbers.")
    if claimed_amount_usd < 0.0 or coverage_limit_usd < 0.0 or deductible_usd < 0.0:
        raise ValueError("Monetary amounts (claimed, limit, deductible) must be non-negative.")
    if not (0.0 < coinsurance_pct <= 1.0):
        raise ValueError(f"coinsurance_pct must be in (0.0, 1.0]; got {coinsurance_pct}.")

    covered_base = min(claimed_amount_usd, coverage_limit_usd)
    after_deductible = covered_base - deductible_usd
    net_payout = max(0.0, round(after_deductible * coinsurance_pct, 2))

    return PayoutCalculation(
        claimed_amount_usd=round(claimed_amount_usd, 2),
        coverage_limit_usd=round(coverage_limit_usd, 2),
        deductible_usd=round(deductible_usd, 2),
        coinsurance_pct=coinsurance_pct,
        net_payout_usd=net_payout,
    )
