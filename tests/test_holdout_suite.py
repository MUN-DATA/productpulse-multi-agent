from pathlib import Path

import pytest
from pydantic import ValidationError

from app.evaluation.holdout import HoldoutSuiteManifest, load_holdout_suite
from app.evaluation.phase5 import diagnosis_schema_sha256
from app.evaluation.suite import load_phase5_suite

HOLDOUT = Path("evaluation/suites/holdout-v0.1.json")
DEVELOPMENT = Path("evaluation/suites/phase5-v0.1.json")


def test_holdout_suite_is_frozen_executed_and_not_used_for_tuning() -> None:
    suite = load_holdout_suite(HOLDOUT)

    assert suite.configuration_frozen is True
    assert suite.paid_execution_authorized is True
    assert suite.paid_run_count == 48
    assert suite.evaluation_result_ref == "evaluation/results/holdout-v0.1.json"
    assert suite.independent_human_reviewer_available is False
    assert suite.output_schema_sha256 == diagnosis_schema_sha256()
    assert len(suite.cases) == 8
    assert all(case.status.value == "Verified" for case in suite.cases)
    assert all(case.truth_frozen and not case.used_for_tuning for case in suite.cases)


def test_holdout_case_ids_do_not_overlap_development_or_reliability_cases() -> None:
    holdout = load_holdout_suite(HOLDOUT)
    development = load_phase5_suite(DEVELOPMENT)

    assert {case.case_id for case in holdout.cases}.isdisjoint(
        {case.case_id for case in development.cases}
    )


def test_holdout_manifest_rejects_tuning_use_or_unfair_approach_order() -> None:
    suite = load_holdout_suite(HOLDOUT)
    payload = suite.model_dump(mode="json")
    payload["cases"][0]["used_for_tuning"] = True
    with pytest.raises(ValidationError):
        HoldoutSuiteManifest.model_validate(payload)

    payload = suite.model_dump(mode="json")
    payload["approaches"] = ["no_reviewer", "single_agent"]
    with pytest.raises(ValidationError, match="fixed order"):
        HoldoutSuiteManifest.model_validate(payload)

    payload = suite.model_dump(mode="json")
    payload["paid_execution_authorized"] = False
    with pytest.raises(ValidationError, match="explicit authorization"):
        HoldoutSuiteManifest.model_validate(payload)
