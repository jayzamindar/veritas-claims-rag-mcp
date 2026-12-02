"""Deterministic PII redactor for SSN, driver's license, bank routing, and DOB."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from veritas_claims_rag_mcp.models.claims import ClaimEvidence, ClaimIntake

_SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_DL_PATTERN = re.compile(
    r"\b(?:DL|Driver'?s?\s*License)\s*[:#-]?\s*[A-Z0-9]{6,12}\b",
    re.IGNORECASE,
)
_ROUTING_PATTERN = re.compile(
    r"\b(?:ABA|Routing(?:\s+Number)?)\s*[:#-]?\s*\d{9}\b",
    re.IGNORECASE,
)
_DOB_PATTERN = re.compile(
    r"\b(?:(?:DOB|Date\s+of\s+Birth)\s*[:#-]?\s*)?"
    r"(?:(?:0[1-9]|1[0-2])/(?:0[1-9]|[12]\d|3[01])/(?:19|20)\d{2}"
    r"|(?:19|20)\d{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01]))\b",
    re.IGNORECASE,
)


class PIIRedactionResult(BaseModel):
    """Immutable PII redaction output and category counts."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    redacted_text: str
    counts: dict[str, int] = Field(default_factory=dict)
    total_redacted: int = Field(default=0, ge=0)


def redact_pii(text: str) -> PIIRedactionResult:
    """Mask SSN, driver's license, bank routing numbers, and DOB in text."""
    counts: dict[str, int] = {
        "ssn": 0,
        "drivers_license": 0,
        "bank_routing": 0,
        "dob": 0,
    }

    result, counts["ssn"] = _SSN_PATTERN.subn("[REDACTED_SSN]", text)
    result, counts["drivers_license"] = _DL_PATTERN.subn("[REDACTED_DL]", result)
    result, counts["bank_routing"] = _ROUTING_PATTERN.subn("[REDACTED_ROUTING]", result)
    result, counts["dob"] = _DOB_PATTERN.subn("[REDACTED_DOB]", result)

    total = sum(counts.values())
    return PIIRedactionResult(redacted_text=result, counts=counts, total_redacted=total)


def redact_claim_intake(claim: ClaimIntake) -> ClaimIntake:
    """Return a copy of ClaimIntake with PII masked across incident_description and evidence."""
    desc_res = redact_pii(claim.incident_description)
    redacted_evidence: list[ClaimEvidence] = []
    for index, ev in enumerate(claim.evidence):
        ev_res = redact_pii(ev.redacted_text)
        extra_count = desc_res.total_redacted if index == 0 else 0
        redacted_evidence.append(
            ev.model_copy(
                update={
                    "redacted_text": ev_res.redacted_text,
                    "pii_redacted_count": (
                        ev.pii_redacted_count + ev_res.total_redacted + extra_count
                    ),
                }
            )
        )
    return claim.model_copy(
        update={
            "incident_description": desc_res.redacted_text,
            "evidence": tuple(redacted_evidence),
        }
    )
