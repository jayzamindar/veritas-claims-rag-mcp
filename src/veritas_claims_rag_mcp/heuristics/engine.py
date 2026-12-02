"""Offline deterministic Tertiary HeuristicsEngine (100% uptime fallback)."""

from __future__ import annotations

from veritas_claims_rag_mcp.guardrails.risk_scorer import score_action_risk
from veritas_claims_rag_mcp.heuristics.coverage_rules import evaluate_coverage_rules
from veritas_claims_rag_mcp.heuristics.exclusion_rules import (
    evaluate_exclusion_ambiguity,
    evaluate_exclusion_rules,
)
from veritas_claims_rag_mcp.heuristics.fraud_rules import evaluate_fraud_rules
from veritas_claims_rag_mcp.models.adjudication import AdjudicationDecision
from veritas_claims_rag_mcp.models.claims import ClaimIntake


class HeuristicsEngine:
    """Evaluates fraud, exclusion, and coverage rules deterministically offline."""

    def evaluate(self, claim: ClaimIntake) -> AdjudicationDecision:
        """Produce a deterministic AdjudicationDecision from ClaimIntake."""
        confidences = [c.confidence for ev in claim.evidence for c in ev.citations]
        citation_confidence = min(confidences) if confidences else 0.0

        fraud_reason = evaluate_fraud_rules(claim)
        if fraud_reason is not None:
            risk_score, tier, _ = score_action_risk("REFER_SIU_FRAUD_INVESTIGATION")
            return AdjudicationDecision(
                claim_id=claim.claim_id,
                action_type="REFER_SIU_FRAUD_INVESTIGATION",
                risk_score=risk_score,
                tier=tier,
                rationale=f"SIU fraud referral triggered: {fraud_reason}.",
                citation_confidence=citation_confidence,
                mitigations=(
                    "Freeze all claim payouts immediately.",
                    "Escalate evidence packet to Special Investigations Unit (SIU).",
                ),
            )

        ambiguity_reason = evaluate_exclusion_ambiguity(claim, citation_confidence)
        if ambiguity_reason is not None:
            risk_score, tier, _ = score_action_risk("ESCALATE_ADJUSTER_REVIEW")
            return AdjudicationDecision(
                claim_id=claim.claim_id,
                action_type="ESCALATE_ADJUSTER_REVIEW",
                risk_score=risk_score,
                tier=tier,
                rationale=f"Escalated for adjuster review: {ambiguity_reason}.",
                citation_confidence=citation_confidence,
                mitigations=(
                    "Hold automated denial or disbursement.",
                    "Assign claim packet to Licensed Senior Adjuster for exclusion review.",
                ),
            )

        matched_exclusion = evaluate_exclusion_rules(claim)
        if matched_exclusion is not None:
            risk_score, tier, _ = score_action_risk("DENY_POLICY_EXCLUSION")
            return AdjudicationDecision(
                claim_id=claim.claim_id,
                action_type="DENY_POLICY_EXCLUSION",
                risk_score=risk_score,
                tier=tier,
                rationale=f"Claim excluded under policy exclusion: '{matched_exclusion}'.",
                citation_confidence=citation_confidence,
                mitigations=("Provide verbatim exclusion citation and appeal instructions.",),
            )

        action_type, rationale, mitigations = evaluate_coverage_rules(claim, citation_confidence)
        risk_score, tier, _ = score_action_risk(action_type)
        return AdjudicationDecision(
            claim_id=claim.claim_id,
            action_type=action_type,
            risk_score=risk_score,
            tier=tier,
            rationale=rationale,
            citation_confidence=citation_confidence,
            mitigations=mitigations,
        )
