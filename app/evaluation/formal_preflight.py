from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import List

from pydantic import Field

from app.baseline.budget import RunBudget
from app.evaluation.phase5 import (
    PHASE5_PROTOCOL_VERSION,
    PHASE5_TOOL_CONTRACT_VERSION,
    EvaluationApproach,
    FrozenRunBudget,
    Phase5EvaluationContract,
    RetryContract,
    assert_fair_agent_comparison,
    diagnosis_schema_sha256,
)
from app.evaluation.suite import Phase5SuiteManifest
from app.models.diagnosis import StrictModel

FORMAL_MODEL = "gpt-5.6-sol"
FORMAL_REASONING_EFFORT = "low"
FORMAL_RETRY = RetryContract(max_attempts=2, backoff_seconds=0.5)


def validate_authorized_cost(raw: str, configured: Decimal) -> Decimal:
    try:
        value = Decimal(raw)
    except InvalidOperation as error:
        raise ValueError("authorized cost must be a decimal") from error
    if value <= 0:
        raise ValueError("authorized cost must be positive")
    if value > configured:
        raise ValueError(
            f"authorized cap {value} exceeds configured PRODUCTPULSE_MAX_COST_USD {configured}"
        )
    return value


class FormalEvaluationPreflight(StrictModel):
    suite_id: str
    suite_version: str
    synthetic_data_only: bool
    protocol_version: str = PHASE5_PROTOCOL_VERSION
    batch_max_cost_usd: str = Field(min_length=1)
    contracts: List[Phase5EvaluationContract] = Field(min_length=3, max_length=3)


def build_formal_agent_preflight(
    suite: Phase5SuiteManifest,
    *,
    max_cost_usd: str = "1.00",
) -> FormalEvaluationPreflight:
    """Freeze a fair, offline-checkable contract for the three Agent approaches."""
    cases = suite.verified_quality_cases
    case_ids = [item.case_id for item in cases]
    snapshots = {
        item.case_id: item.data_snapshot_version
        for item in cases
        if item.data_snapshot_version is not None
    }
    suite.assert_verified_quality_run(case_ids, snapshots)

    budget = FrozenRunBudget.from_budget(
        RunBudget(
            max_steps=8,
            max_input_tokens=40_000,
            max_output_tokens=5_000,
            max_cost_usd=Decimal(max_cost_usd),
            timeout_seconds=180,
        )
    )
    contracts = [
        Phase5EvaluationContract(
            approach=approach,
            model_name=FORMAL_MODEL,
            reasoning_effort=FORMAL_REASONING_EFFORT,
            tool_contract_version=PHASE5_TOOL_CONTRACT_VERSION,
            output_schema_sha256=diagnosis_schema_sha256(),
            case_ids=case_ids,
            data_snapshot_versions=snapshots,
            run_budget=budget,
            retry=FORMAL_RETRY,
            tools_enabled=True,
            internal_data_enabled=True,
            reviewer_enabled=approach == EvaluationApproach.multi_agent,
        )
        for approach in (
            EvaluationApproach.single_agent,
            EvaluationApproach.multi_agent,
            EvaluationApproach.no_reviewer,
        )
    ]
    assert_fair_agent_comparison(contracts)
    return FormalEvaluationPreflight(
        suite_id=suite.suite_id,
        suite_version=suite.suite_version,
        synthetic_data_only=suite.synthetic_data_only,
        batch_max_cost_usd=max_cost_usd,
        contracts=contracts,
    )
