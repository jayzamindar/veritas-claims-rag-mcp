"""Deterministic coverage and auto-approval rules."""

from __future__ import annotations

from veritas_claims_rag_mcp.guardrails.payout_calculator import calculate_payout
from veritas_claims_rag_mcp.guardrails.quarantine import (
    AUTO_APPROVAL_MIN_CONFIDENCE,
    AUTO_APPROVAL_PAYOUT_CEILING_USD,
)
from veritas_claims_rag_mcp.models.claims import ClaimIntake
from veritas_claims_rag_mcp.models.enums import ActionType


def evaluate_coverage_rules(
    claim: ClaimIntake,
    citation_confidence: float,
) -> tuple[ActionType, str, tuple[str, ...]]:
    """Evaluate policy status, missing docs, and payout ceiling deterministically."""
    if not claim.policy.policy_active:
        return (
            "DENY_POLICY_EXCLUSION",
            f"Policy {claim.policy.policy_id} is inactive at time of claim.",
            ("Verify policy lapse/cancellation notice before final denial.",),
        )

    if claim.missing_docs:
        missing = ", ".join(claim.missing_doc_types) or "supporting documentation"
        return (
            "REQUEST_SUPPORTING_DOCS",
            f"Claim {claim.claim_id} requires missing documents: {missing}.",
            (f"Request claimant upload of: {missing}.",),
        )

    payout = calculate_payout(
        claimed_amount_usd=claim.claimed_amount_usd,
        coverage_limit_usd=claim.policy.coverage_limit_usd,
        deductible_usd=claim.policy.deductible_usd,
        coinsurance_pct=claim.policy.coinsurance_pct,
    )

    if (
        payout.net_payout_usd <= AUTO_APPROVAL_PAYOUT_CEILING_USD
        and citation_confidence >= AUTO_APPROVAL_MIN_CONFIDENCE
    ):
        return (
            "APPROVE_STANDARD_PAYOUT",
            f"Eligible for standard payout (${payout.net_payout_usd:.2f} <= $2500.00).",
            ("Standard settlement hold window applies.",),
        )

    return (
        "ESCALATE_ADJUSTER_REVIEW",
        (
            f"Claim requires senior adjuster review (net_payout=${payout.net_payout_usd:.2f}, "
            f"confidence={citation_confidence:.2f})."
        ),
        (
            "Hold automated disbursement.",
            "Assign claim packet to Licensed Senior Adjuster.",
        ),
    )
