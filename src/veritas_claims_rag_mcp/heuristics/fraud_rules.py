"""Deterministic SIU fraud referral rules."""

from __future__ import annotations

from veritas_claims_rag_mcp.models.claims import ClaimIntake


def evaluate_fraud_rules(claim: ClaimIntake) -> str | None:
    """Return SIU trigger reason when anomaly, duplicate-claim, or inception thresholds trip."""
    reasons: list[str] = []
    if claim.anomaly_indicator_count >= 2:
        reasons.append(f"anomaly_indicator_count={claim.anomaly_indicator_count} (>= 2)")
    if claim.duplicate_claim_within_days is not None and claim.duplicate_claim_within_days <= 30:
        reasons.append(f"duplicate_claim_within_days={claim.duplicate_claim_within_days} (<= 30)")
    if claim.policy.days_since_policy_inception <= 14:
        reasons.append(
            f"days_since_policy_inception={claim.policy.days_since_policy_inception} (<= 14)"
        )
    if not reasons:
        return None
    return "; ".join(reasons)
