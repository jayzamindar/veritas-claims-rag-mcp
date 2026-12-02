"""1-5 safety risk scoring across the 4-tier Traffic-Light matrix."""

from __future__ import annotations

from veritas_claims_rag_mcp.models.enums import (
    TIER_COLORS,
    VALID_ACTION_TYPES,
    ActionType,
    TrafficLightTier,
)

_ACTION_RISK_MAP: dict[ActionType, tuple[int, TrafficLightTier]] = {
    "APPROVE_STANDARD_PAYOUT": (1, "GREEN"),
    "REQUEST_SUPPORTING_DOCS": (2, "YELLOW"),
    "DENY_POLICY_EXCLUSION": (2, "YELLOW"),
    "ESCALATE_ADJUSTER_REVIEW": (3, "RED"),
    "REFER_SIU_FRAUD_INVESTIGATION": (4, "RED"),
    "QUARANTINE_CLAIM": (5, "QUARANTINE"),
}


def score_action_risk(action_type: str) -> tuple[int, TrafficLightTier, str]:
    """Return (risk_score, tier, tier_color) for an action_type, defaulting to QUARANTINE."""
    if action_type not in VALID_ACTION_TYPES:
        return (5, "QUARANTINE", TIER_COLORS["QUARANTINE"])
    typed_action: ActionType = action_type  # type: ignore[assignment]
    score, tier = _ACTION_RISK_MAP[typed_action]
    return (score, tier, TIER_COLORS[tier])
