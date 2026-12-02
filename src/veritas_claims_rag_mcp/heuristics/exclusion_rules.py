"""Deterministic policy exclusion rules with Unicode NFKC normalization."""

from __future__ import annotations

import re
import unicodedata

from veritas_claims_rag_mcp.models.claims import ClaimIntake

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def normalize_nfkc(value: str) -> str:
    """Normalize text using Unicode NFKC, strip whitespace, and casefold."""
    return unicodedata.normalize("NFKC", value).strip().casefold()


def evaluate_exclusion_rules(claim: ClaimIntake) -> str | None:
    """Return matched exclusion clause string if incident triggers a policy exclusion."""
    if not claim.policy.exclusions:
        return None
    description_norm = normalize_nfkc(claim.incident_description)
    for exclusion in claim.policy.exclusions:
        term = normalize_nfkc(exclusion)
        if term and term in description_norm:
            return exclusion
    return None


def evaluate_exclusion_ambiguity(
    claim: ClaimIntake,
    citation_confidence: float,
) -> str | None:
    """Return ambiguity reason if an exclusion is partially matched or low-confidence."""
    if not claim.policy.exclusions:
        return None
    description_norm = normalize_nfkc(claim.incident_description)
    exact = evaluate_exclusion_rules(claim)
    if exact is not None and citation_confidence < 0.70:
        return (
            f"Partial exclusion ambiguity for '{exact}' "
            f"(citation_confidence={citation_confidence:.2f} < 0.70)"
        )
    if exact is None:
        desc_tokens = set(_TOKEN_RE.findall(description_norm))
        for exclusion in claim.policy.exclusions:
            excl_tokens = [
                tok for tok in _TOKEN_RE.findall(normalize_nfkc(exclusion)) if len(tok) >= 4
            ]
            if len(excl_tokens) >= 2:
                matched = sum(1 for tok in excl_tokens if tok in desc_tokens)
                if 0 < matched <= len(excl_tokens) and (matched / len(excl_tokens)) >= 0.5:
                    return f"Partial exclusion token overlap for '{exclusion}'"
    return None
