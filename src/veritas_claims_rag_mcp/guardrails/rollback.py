"""Deterministic rollback and human escalation synthesis mapped to ActionType."""

from __future__ import annotations

from veritas_claims_rag_mcp.models.adjudication import RollbackPlan
from veritas_claims_rag_mcp.models.enums import VALID_ACTION_TYPES, ActionType

_ROLLBACK_TEMPLATES: dict[ActionType, tuple[str, tuple[str, ...], int]] = {
    "APPROVE_STANDARD_PAYOUT": (
        "Claims Operations Ledger",
        (
            "Hold disbursement batch for 15-minute settlement window.",
            "Void ACH/check reference if claimant or policy status changes.",
            "Record reversal event in audit ledger.",
        ),
        24,
    ),
    "REQUEST_SUPPORTING_DOCS": (
        "Claimant Portal & Intake Queue",
        (
            "Pause adjudication SLA clock pending document upload.",
            "Cancel automated reminder workflow if documents arrive.",
            "Re-route to standard intake upon receipt.",
        ),
        72,
    ),
    "DENY_POLICY_EXCLUSION": (
        "Senior Claims Examiner",
        (
            "Preserve verbatim exclusion clause snapshot in ledger.",
            "Reopen claim immediately if claimant files formal appeal with new evidence.",
            "Escalate contested denial to Senior Claims Examiner within 24h.",
        ),
        48,
    ),
    "ESCALATE_ADJUSTER_REVIEW": (
        "Licensed Senior Adjuster",
        (
            "Lock automated payout disbursement.",
            "Assign claim packet and redacted evidence to Licensed Senior Adjuster.",
            "Require dual-signature override before any funds release.",
        ),
        24,
    ),
    "REFER_SIU_FRAUD_INVESTIGATION": (
        "Special Investigations Unit (SIU)",
        (
            "Freeze all payouts and linked policy disbursements immediately.",
            "Preserve immutable evidence snapshot and anomaly indicators for SIU.",
            "Require SIU clearance token before claim can re-enter adjudication.",
        ),
        4,
    ),
    "QUARANTINE_CLAIM": (
        "AI Governance & Principal Adjuster",
        (
            "Isolate claim in fail-closed quarantine queue with zero automated execution.",
            "Preserve raw decision telemetry and guardrail failure reason.",
            "Require manual Principal Adjuster review and re-adjudication.",
        ),
        4,
    ),
}


def synthesize_rollback(action_type: ActionType, claim_id: str) -> RollbackPlan:
    """Synthesize a deterministic RollbackPlan for the given ActionType and claim_id."""
    if action_type not in VALID_ACTION_TYPES:
        raise ValueError(f"Unsupported ActionType for rollback synthesis: {action_type}")
    target, steps, sla_hours = _ROLLBACK_TEMPLATES[action_type]
    scoped_steps = tuple(f"[{claim_id}] {step}" for step in steps)
    return RollbackPlan(
        action_type=action_type,
        escalation_target=target,
        steps=scoped_steps,
        sla_hours=sla_hours,
    )
