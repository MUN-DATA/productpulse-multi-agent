import os
from pathlib import Path

import pytest

from app.config import Settings
from app.evaluation.holdout import load_holdout_suite
from app.evaluation.holdout_preflight import (
    assert_holdout_database_ready,
    build_holdout_preflight,
)
from app.evaluation.suite import CaseStatus

MANIFEST = Path("evaluation/suites/holdout-v0.1.json")
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


def test_verified_holdout_preflight_freezes_fair_48_call_plan() -> None:
    suite = load_holdout_suite(MANIFEST)
    preflight = build_holdout_preflight(suite)

    assert preflight.planned_model_calls == 48
    assert preflight.paid_execution_authorized is True
    assert [contract.approach.value for contract in preflight.contracts] == [
        "single_agent",
        "no_reviewer",
    ]
    first, second = preflight.contracts
    for field in (
        "model_name",
        "reasoning_effort",
        "tool_contract_version",
        "output_schema_sha256",
        "case_ids",
        "data_snapshot_versions",
        "run_budget",
        "retry",
    ):
        assert getattr(first, field) == getattr(second, field)


def test_holdout_preflight_refuses_planned_or_unfrozen_truth() -> None:
    suite = load_holdout_suite(MANIFEST)
    planned = suite.model_copy(
        update={
            "cases": [
                suite.cases[0].model_copy(update={"status": CaseStatus.planned}),
                *suite.cases[1:],
            ]
        }
    )
    with pytest.raises(ValueError, match="data contract"):
        build_holdout_preflight(planned)

    unfrozen = suite.model_copy(
        update={
            "cases": [
                suite.cases[0].model_copy(update={"truth_frozen": False}),
                *suite.cases[1:],
            ]
        }
    )
    with pytest.raises(ValueError, match="frozen Golden"):
        build_holdout_preflight(unfrozen)


def test_holdout_database_preflight_checks_every_frozen_snapshot() -> None:
    suite = load_holdout_suite(MANIFEST)
    assert_holdout_database_ready(Settings(database_url=DATABASE_URL), suite)
