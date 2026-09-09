from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.evaluation.suite import (
    CaseStatus,
    Phase5SuiteManifest,
    load_phase5_suite,
)

MANIFEST = Path("evaluation/suites/phase5-v0.1.json")


def test_phase5_catalog_has_two_separate_layers_and_honest_readiness() -> None:
    suite = load_phase5_suite(MANIFEST)

    assert suite.summary() == {
        "catalog_total": 30,
        "diagnosis_quality_total": 20,
        "engineering_reliability_total": 10,
        "verified_quality_ready": 20,
        "verified_engineering_ready": 10,
        "planned": 0,
    }
    assert [item.case_id for item in suite.verified_quality_cases] == [
        "PP-G-001",
        "PP-G-002",
        "PP-G-003",
        "PP-G-004",
        "PP-G-005",
        "PP-G-006",
        "PP-G-007",
        "PP-G-008",
        "PP-G-009",
        "PP-G-010",
        "PP-G-011",
        "PP-G-012",
        "PP-G-013",
        "PP-G-014",
        "PP-G-015",
        "PP-G-016",
        "PP-G-017",
        "PP-G-018",
        "PP-G-019",
        "PP-G-020",
    ]


def test_planned_case_cannot_enter_quality_denominator() -> None:
    suite = load_phase5_suite(MANIFEST)
    payload = suite.model_dump(mode="json")
    payload["cases"][10]["status"] = CaseStatus.planned

    with pytest.raises(ValidationError, match="planned cases cannot enter"):
        Phase5SuiteManifest.model_validate(payload)


def test_formal_run_cannot_silently_include_a_planned_case() -> None:
    suite = load_phase5_suite(MANIFEST)
    verified = suite.verified_quality_cases
    case_ids = [item.case_id for item in verified]
    snapshots = {item.case_id: item.data_snapshot_version for item in verified}

    suite.assert_verified_quality_run(case_ids, snapshots)
    with pytest.raises(ValueError, match="exactly the verified quality cases"):
        suite.assert_verified_quality_run(case_ids[:-1], snapshots)


def test_engineering_case_cannot_inflate_diagnosis_quality_denominator() -> None:
    suite = load_phase5_suite(MANIFEST)
    payload = suite.model_dump(mode="json")
    index = next(
        position
        for position, item in enumerate(payload["cases"])
        if item["case_id"] == "PP-R-001"
    )
    payload["cases"][index]["included_in_quality_denominator"] = True

    with pytest.raises(ValidationError, match="engineering cases cannot enter"):
        Phase5SuiteManifest.model_validate(payload)


def test_verified_engineering_case_requires_test_reference() -> None:
    suite = load_phase5_suite(MANIFEST)
    payload = suite.model_dump(mode="json")
    index = next(
        position
        for position, item in enumerate(payload["cases"])
        if item["case_id"] == "PP-R-010"
    )
    payload["cases"][index]["verification_refs"] = []

    with pytest.raises(ValidationError, match="require test references"):
        Phase5SuiteManifest.model_validate(payload)


def test_engineering_verification_references_resolve_to_collected_tests() -> None:
    suite = load_phase5_suite(MANIFEST)
    verified_engineering = [
        item
        for item in suite.cases
        if item.case_id.startswith("PP-R-") and item.status == CaseStatus.verified
    ]

    for case in verified_engineering:
        for reference in case.verification_refs:
            path_text, test_name = reference.split("::", maxsplit=1)
            path = Path(path_text)
            assert path.is_file(), f"{case.case_id} references missing file {path}"
            assert f"def {test_name}(" in path.read_text(encoding="utf-8")


def test_suite_rejects_duplicate_case_identity() -> None:
    suite = load_phase5_suite(MANIFEST)
    payload = suite.model_dump(mode="json")
    payload["cases"][-1] = payload["cases"][0]

    with pytest.raises(ValidationError, match="duplicate case identities"):
        Phase5SuiteManifest.model_validate(payload)
