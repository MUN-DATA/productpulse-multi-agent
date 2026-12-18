from __future__ import annotations

from decimal import Decimal
from typing import List

from app.baseline.budget import RunBudget
from app.config import Settings
from app.evaluation.golden import GoldenScoringRepository
from app.evaluation.holdout import HoldoutSuiteManifest
from app.evaluation.phase5 import (
    PHASE5_PROTOCOL_VERSION,
    EvaluationApproach,
    FrozenRunBudget,
    Phase5EvaluationContract,
    RetryContract,
)
from app.models.diagnosis import StrictModel
from app.repositories.investigation import InvestigationRepository


class HoldoutPreflight(StrictModel):
    suite_id: str
    suite_version: str
    repetitions_per_case: int
    planned_model_calls: int
    paid_execution_authorized: bool
    contracts: List[Phase5EvaluationContract]


def build_holdout_preflight(
    suite: HoldoutSuiteManifest,
    *,
    max_cost_usd: str = "1.00",
) -> HoldoutPreflight:
    if any(case.status.value != "Verified" for case in suite.cases):
        raise ValueError("holdout preflight requires every case data contract to be Verified")
    if any(not case.truth_frozen for case in suite.cases):
        raise ValueError("holdout preflight requires frozen Golden truth")

    case_ids = [case.case_id for case in suite.cases]
    snapshots = {case.case_id: case.data_snapshot_version for case in suite.cases}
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
            protocol_version=PHASE5_PROTOCOL_VERSION,
            approach=EvaluationApproach(approach),
            model_name=suite.model_name,
            reasoning_effort=suite.reasoning_effort,
            tool_contract_version=suite.tool_contract_version,
            output_schema_sha256=suite.output_schema_sha256,
            case_ids=case_ids,
            data_snapshot_versions=snapshots,
            run_budget=budget,
            retry=RetryContract(max_attempts=2, backoff_seconds=0.5),
            tools_enabled=True,
            internal_data_enabled=True,
            reviewer_enabled=False,
        )
        for approach in suite.approaches
    ]
    return HoldoutPreflight(
        suite_id=suite.suite_id,
        suite_version=suite.suite_version,
        repetitions_per_case=suite.repetitions_per_case,
        planned_model_calls=len(case_ids) * len(contracts) * suite.repetitions_per_case,
        paid_execution_authorized=suite.paid_execution_authorized,
        contracts=contracts,
    )


def assert_holdout_database_ready(
    settings: Settings,
    suite: HoldoutSuiteManifest,
) -> None:
    investigations = InvestigationRepository(settings)
    golden_cases = GoldenScoringRepository(settings)
    failures = []
    for case in suite.cases:
        investigation_id = f"investigation:{case.case_id.lower()}"
        try:
            task = investigations.get(investigation_id)
            golden = golden_cases.get_for_investigation(investigation_id)
        except (KeyError, LookupError) as error:
            failures.append(f"{case.case_id}: {type(error).__name__}")
            continue
        if task.data_snapshot_version != case.data_snapshot_version:
            failures.append(f"{case.case_id}: runtime snapshot mismatch")
        if golden.data_snapshot_version != case.data_snapshot_version:
            failures.append(f"{case.case_id}: Golden snapshot mismatch")
    if failures:
        raise RuntimeError(
            "Holdout database preflight failed before model calls: " + "; ".join(failures)
        )
