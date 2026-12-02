"""Deterministic guardrails: payout math, risk scoring, rollback, and quarantine."""

from __future__ import annotations

from veritas_claims_rag_mcp.guardrails.catalog import (
    CatalogNotFoundError,
    PolicyCatalogEntry,
    load_policy_catalog,
    lookup_policy_mapping,
)
from veritas_claims_rag_mcp.guardrails.payout_calculator import calculate_payout
from veritas_claims_rag_mcp.guardrails.quarantine import (
    AUTO_APPROVAL_MIN_CONFIDENCE,
    AUTO_APPROVAL_PAYOUT_CEILING_USD,
    GuardrailEngine,
)
from veritas_claims_rag_mcp.guardrails.risk_scorer import score_action_risk
from veritas_claims_rag_mcp.guardrails.rollback import synthesize_rollback

__all__ = [
    "AUTO_APPROVAL_MIN_CONFIDENCE",
    "AUTO_APPROVAL_PAYOUT_CEILING_USD",
    "CatalogNotFoundError",
    "GuardrailEngine",
    "PolicyCatalogEntry",
    "calculate_payout",
    "load_policy_catalog",
    "lookup_policy_mapping",
    "score_action_risk",
    "synthesize_rollback",
]
