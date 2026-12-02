"""Canonical domain enums and Traffic-Light risk matrix constants."""

from __future__ import annotations

from typing import Literal

ActionType = Literal[
    "APPROVE_STANDARD_PAYOUT",
    "REQUEST_SUPPORTING_DOCS",
    "ESCALATE_ADJUSTER_REVIEW",
    "REFER_SIU_FRAUD_INVESTIGATION",
    "DENY_POLICY_EXCLUSION",
    "QUARANTINE_CLAIM",
]

VALID_ACTION_TYPES: frozenset[str] = frozenset(
    {
        "APPROVE_STANDARD_PAYOUT",
        "REQUEST_SUPPORTING_DOCS",
        "ESCALATE_ADJUSTER_REVIEW",
        "REFER_SIU_FRAUD_INVESTIGATION",
        "DENY_POLICY_EXCLUSION",
        "QUARANTINE_CLAIM",
    }
)

TrafficLightTier = Literal["GREEN", "YELLOW", "RED", "QUARANTINE"]

TIER_COLORS: dict[TrafficLightTier, str] = {
    "GREEN": "#1b5e20",
    "YELLOW": "#b26a00",
    "RED": "#c62828",
    "QUARANTINE": "#4a0007",
}

EngineSource = Literal["primary", "secondary", "tertiary"]
