from __future__ import annotations

from pathlib import Path

from app.evaluation.formal_preflight import (
    FORMAL_MODEL,
    FORMAL_REASONING_EFFORT,
    build_formal_agent_preflight,
)
from app.evaluation.phase5 import EvaluationApproach, assert_fair_agent_comparison
from app.evaluation.suite import load_phase5_suite

MANIFEST = Path("evaluation/suites/phase5-v0.1.json")


def test_formal_preflight_freezes_all_twenty_verified_quality_cases() -> None:
    preflight = build_formal_agent_preflight(load_phase5_suite(MANIFEST))

    assert len(preflight.contracts) == 3
    assert preflight.batch_max_cost_usd == "1.00"
    assert preflight.contracts[0].case_ids == [
        f"PP-G-{index:03d}" for index in range(1, 21)
    ]
    assert all(contract.model_name == FORMAL_MODEL for contract in preflight.contracts)
    assert all(
        contract.reasoning_effort == FORMAL_REASONING_EFFORT
        for contract in preflight.contracts
    )
    assert_fair_agent_comparison(preflight.contracts)


def test_only_multi_agent_contract_enables_reviewer() -> None:
    preflight = build_formal_agent_preflight(load_phase5_suite(MANIFEST))
    reviewer_by_approach = {
        contract.approach: contract.reviewer_enabled
        for contract in preflight.contracts
    }

    assert reviewer_by_approach == {
        EvaluationApproach.single_agent: False,
        EvaluationApproach.multi_agent: True,
        EvaluationApproach.no_reviewer: False,
    }
