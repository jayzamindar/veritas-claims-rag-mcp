"""Deterministic Golden Evaluation Gate validating evals/golden_cases.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from veritas_claims_rag_mcp.guardrails.quarantine import GuardrailEngine
from veritas_claims_rag_mcp.heuristics.engine import HeuristicsEngine
from veritas_claims_rag_mcp.models.claims import ClaimIntake

_GOLDEN_PATH = Path(__file__).resolve().parents[1] / "evals" / "golden_cases.json"


def _load_golden_cases() -> list[dict[str, Any]]:
    raw = json.loads(_GOLDEN_PATH.read_text(encoding="utf-8"))
    cases = raw.get("cases", [])
    assert isinstance(cases, list) and len(cases) == 5
    return cases


@pytest.mark.parametrize("case", _load_golden_cases(), ids=lambda c: str(c["id"]))
def test_golden_eval_guardrail_gate(case: dict[str, Any]) -> None:
    """Validate GuardrailEngine against each golden case in evals/golden_cases.json."""
    inp = case["input"]
    expected = case["expected"]

    claim = ClaimIntake.model_validate(inp["claim"])
    plan = GuardrailEngine().enforce(
        claim=claim,
        proposed_action=str(inp["proposed_action"]),
        rationale=str(inp["rationale"]),
        citation_confidence=float(inp["citation_confidence"]),
        mitigations=tuple(str(m) for m in inp.get("mitigations", [])),
    )

    assert plan.action_type == expected["action_type"]
    assert plan.risk_score == expected["risk_score"]
    assert plan.tier == expected["tier"]
    assert plan.quarantined is expected["quarantined"]
    assert plan.quarantine_reason == expected["quarantine_reason"]
    assert (plan.risk_score >= 3) is expected["requires_hitl"]
    assert plan.execution_payload.payout_calculation.net_payout_usd == pytest.approx(
        expected["net_payout_usd"]
    )
    assert plan.execution_payload.rollback.action_type == expected["action_type"]
    assert len(plan.execution_payload.rollback.steps) >= 1


def test_golden_eval_heuristics_alignment() -> None:
    """Verify HeuristicsEngine produces expected actions for EVAL-001 through EVAL-004."""
    cases = {c["id"]: c for c in _load_golden_cases()}
    heuristics = HeuristicsEngine()
    guardrails = GuardrailEngine()

    for case_id in ("EVAL-001", "EVAL-002", "EVAL-003"):
        case = cases[case_id]
        claim = ClaimIntake.model_validate(case["input"]["claim"])
        decision = heuristics.evaluate(claim)
        plan = guardrails.enforce_decision(claim, decision)
        assert plan.action_type == case["expected"]["action_type"]
        assert plan.tier == case["expected"]["tier"]
        assert plan.quarantined is False

    # EVAL-004 triggers SIU referral in heuristics and passes guardrails with mitigations
    siu_claim = ClaimIntake.model_validate(cases["EVAL-004"]["input"]["claim"])
    siu_decision = heuristics.evaluate(siu_claim)
    assert siu_decision.action_type == "REFER_SIU_FRAUD_INVESTIGATION"
    assert len(siu_decision.mitigations) >= 1
    siu_plan = guardrails.enforce_decision(siu_claim, siu_decision)
    assert siu_plan.action_type == "REFER_SIU_FRAUD_INVESTIGATION"
    assert siu_plan.risk_score == 4
    assert siu_plan.tier == "RED"
