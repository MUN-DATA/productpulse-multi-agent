import importlib.util
from collections import Counter
from pathlib import Path

from app.evaluation.holdout2 import HOLDOUT2_WORKFLOW_CASE_RUNS, load_holdout2_manifest
from app.evaluation.holdout2_catalog import EXPECTED_CATEGORY_COUNTS
from app.evaluation.holdout2_preflight import validate_holdout2_leakage
from app.evaluation.phase5 import diagnosis_schema_sha256
from app.models.evidence import SourceType

MANIFEST_PATH = Path("evaluation/suites/holdout-v0.2.json")
SEED_PATH = Path("sql/seeds/holdout2_001_036.sql")


def _builder_module():
    spec = importlib.util.spec_from_file_location(
        "build_holdout2_assets", Path("scripts/build_holdout2_assets.py")
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_holdout2_has_36_distinct_frozen_multisource_cases() -> None:
    suite = load_holdout2_manifest(MANIFEST_PATH)

    assert len(suite.cases) == 36
    assert suite.workflow_case_run_count == HOLDOUT2_WORKFLOW_CASE_RUNS == 216
    assert suite.repetitions_per_case == 3
    assert suite.paid_execution_authorized is False
    assert suite.paid_run_count == 0
    assert suite.output_schema_sha256 == diagnosis_schema_sha256()
    assert Counter(case.primary_category for case in suite.cases) == Counter(
        EXPECTED_CATEGORY_COUNTS
    )
    assert all(set(case.golden.required_sources) == set(SourceType) for case in suite.cases)
    assert all(case.behavior and case.feedback and case.changes for case in suite.cases)
    assert all(case.truth_frozen and not case.used_for_tuning for case in suite.cases)


def test_holdout2_generated_manifest_and_seed_are_reproducible() -> None:
    builder = _builder_module()
    stored = load_holdout2_manifest(MANIFEST_PATH)
    generated = builder.build_manifest()

    assert generated == stored
    assert builder.build_seed(generated) == SEED_PATH.read_text(encoding="utf-8")


def test_holdout2_has_no_exact_or_near_isomorphic_leakage() -> None:
    report = validate_holdout2_leakage(load_holdout2_manifest(MANIFEST_PATH))

    assert report.passed is True
    assert report.exact_id_overlaps == []
    assert report.normalized_text_duplicates == []
    assert report.approximate_title_pairs == []
    assert report.near_isomorphic_signature_pairs == []
