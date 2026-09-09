import json
from pathlib import Path

SUITE = Path("evaluation/suites/phase6-opportunity-v0.1.json")


def test_opportunity_suite_freezes_three_distinct_planned_cases() -> None:
    payload = json.loads(SUITE.read_text(encoding="utf-8"))
    cases = payload["cases"]

    assert payload["data_classification"] == "synthetic"
    assert [case["case_id"] for case in cases] == ["PP-O-001", "PP-O-002", "PP-O-003"]
    assert len({case["variation_axis"] for case in cases}) == 3
    assert all(case["truth_frozen"] for case in cases)
    assert all(case["status"] == "Planned" for case in cases)
    assert not any(case["runtime_data_ready"] for case in cases)


def test_opportunity_suite_covers_both_hitl_outcomes() -> None:
    cases = json.loads(SUITE.read_text(encoding="utf-8"))["cases"]

    assert {case["expected_hitl"] for case in cases} == {True, False}
