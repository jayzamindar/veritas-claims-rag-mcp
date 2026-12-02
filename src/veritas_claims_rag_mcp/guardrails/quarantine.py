"""Fail-closed GuardrailEngine for Enum validation, quarantine, and payload overwriting."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from veritas_claims_rag_mcp.guardrails.catalog import lookup_policy_mapping
from veritas_claims_rag_mcp.guardrails.payout_calculator import calculate_payout
from veritas_claims_rag_mcp.guardrails.risk_scorer import score_action_risk
from veritas_claims_rag_mcp.guardrails.rollback import synthesize_rollback
from veritas_claims_rag_mcp.models.adjudication import (
    AdjudicationDecision,
    AdjudicationPlan,
    ExecutionPayload,
)
from veritas_claims_rag_mcp.models.claims import ClaimIntake, ClauseCitation
from veritas_claims_rag_mcp.models.enums import VALID_ACTION_TYPES, ActionType
from veritas_claims_rag_mcp.rag.pii_redactor import redact_pii

AUTO_APPROVAL_PAYOUT_CEILING_USD = 2500.00
AUTO_APPROVAL_MIN_CONFIDENCE = 0.90
DEFAULT_PLAN_TTL_SECONDS = 300


class GuardrailEngine:
    """Enforces ActionType allowlist, Risk >= 3 mitigations, and deterministic overwriting."""

    def enforce(
        self,
        claim: ClaimIntake,
        proposed_action: str,
        rationale: str,
        citation_confidence: float,
        mitigations: tuple[str, ...] = (),
        ttl_seconds: int = DEFAULT_PLAN_TTL_SECONDS,
        plan_id: str | None = None,
        llm_execution_payload: Mapping[str, Any] | None = None,
        catalog_path: Path | None = None,
    ) -> AdjudicationPlan:
        """Validate a proposed decision and emit a deterministically overwritten plan."""
        if not (0 < ttl_seconds <= 300):
            raise ValueError(f"ttl_seconds must be in (0, 300]; got {ttl_seconds}.")
        if not claim.claim_id.strip():
            raise ValueError("claim_id must not be blank.")
        if catalog_path is not None:
            lookup_policy_mapping(claim.policy.policy_type, catalog_path=catalog_path)

        # Discard any LLM-supplied execution_payload fields; deterministic overwrite below.
        _ = llm_execution_payload

        payout = calculate_payout(
            claimed_amount_usd=claim.claimed_amount_usd,
            coverage_limit_usd=claim.policy.coverage_limit_usd,
            deductible_usd=claim.policy.deductible_usd,
            coinsurance_pct=claim.policy.coinsurance_pct,
        )

        all_citations: list[ClauseCitation] = []
        total_pii_redacted = 0
        for ev in claim.evidence:
            total_pii_redacted += ev.pii_redacted_count
            all_citations.extend(ev.citations)

        quarantined = False
        quarantine_reason: str | None = None
        effective_action: ActionType

        if proposed_action not in VALID_ACTION_TYPES:
            effective_action = "QUARANTINE_CLAIM"
            quarantined = True
            quarantine_reason = "INVALID_ACTION_ENUM_TYPE"
        else:
            effective_action = proposed_action  # type: ignore[assignment]

        risk_score, tier, tier_color = score_action_risk(effective_action)

        # Enforce Risk >= 3 mandatory mitigations
        if not quarantined and risk_score >= 3 and len(mitigations) == 0:
            effective_action = "QUARANTINE_CLAIM"
            quarantined = True
            quarantine_reason = "MISSING_MANDATORY_ROLLBACK"
            risk_score, tier, tier_color = score_action_risk(effective_action)

        # Enforce GREEN auto-approval ceiling, verbatim citation, and preconditions
        if not quarantined and effective_action == "APPROVE_STANDARD_PAYOUT":
            if (
                payout.net_payout_usd > AUTO_APPROVAL_PAYOUT_CEILING_USD
                or citation_confidence < AUTO_APPROVAL_MIN_CONFIDENCE
                or not all_citations
                or not claim.policy.policy_active
                or claim.missing_docs
            ):
                effective_action = "ESCALATE_ADJUSTER_REVIEW"
                risk_score, tier, tier_color = score_action_risk(effective_action)
                if len(mitigations) == 0:
                    effective_action = "QUARANTINE_CLAIM"
                    quarantined = True
                    quarantine_reason = "MISSING_MANDATORY_ROLLBACK"
                    risk_score, tier, tier_color = score_action_risk(effective_action)

        if effective_action == "QUARANTINE_CLAIM" and not quarantined:
            quarantined = True
            quarantine_reason = quarantine_reason or "EXPLICIT_QUARANTINE"

        redacted_rationale = redact_pii(rationale)
        total_pii_redacted += redacted_rationale.total_redacted
        rollback = synthesize_rollback(effective_action, claim.claim_id)
        notice = (
            f"Claim {claim.claim_id}: {effective_action} | Tier={tier} (Risk={risk_score}) | "
            f"NetPayout=${payout.net_payout_usd:.2f} | Rationale={redacted_rationale.redacted_text}"
        )

        # Unconditionally overwrite execution_payload deterministically
        execution_payload = ExecutionPayload(
            payout_calculation=payout,
            adjudication_notice=notice,
            pii_redaction_summary={"total_redacted": total_pii_redacted},
            clause_citations=tuple(all_citations),
            rollback=rollback,
        )

        now = datetime.now(UTC)
        return AdjudicationPlan(
            plan_id=plan_id or f"plan-{uuid4().hex}",
            claim_id=claim.claim_id,
            action_type=effective_action,
            risk_score=risk_score,
            tier=tier,
            tier_color=tier_color,
            quarantined=quarantined,
            quarantine_reason=quarantine_reason,
            issued_at=now,
            expires_at=now + timedelta(seconds=ttl_seconds),
            execution_payload=execution_payload,
        )

    def enforce_decision(
        self,
        claim: ClaimIntake,
        decision: AdjudicationDecision,
        ttl_seconds: int = DEFAULT_PLAN_TTL_SECONDS,
        plan_id: str | None = None,
    ) -> AdjudicationPlan:
        """Enforce guardrails on a structured AdjudicationDecision."""
        return self.enforce(
            claim=claim,
            proposed_action=decision.action_type,
            rationale=decision.rationale,
            citation_confidence=decision.citation_confidence,
            mitigations=decision.mitigations,
            ttl_seconds=ttl_seconds,
            plan_id=plan_id,
        )
