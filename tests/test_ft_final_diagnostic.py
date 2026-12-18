import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# ruff: noqa: E402
from experiments.evidence_relation_classifier.final_inference_diagnostic import (
    DEFINITIONS,
    TASKS,
    messages,
    parse,
    passes,
    select_rows,
)


def test_balanced_selection_and_shared_definitions_without_answers():
    rows = select_rows()
    assert Counter(r["label"] for r in rows) == dict.fromkeys(
        ["support", "contradict", "scope_gap", "irrelevant"], 10)
    assert Counter(r["audit_split"] for r in rows) == {"dev": 24, "hard_dev": 16}
    for row in rows:
        for stage in TASKS:
            msg = messages(row, stage)
            assert msg[0]["content"].startswith(DEFINITIONS)
            payload = json.loads(msg[1]["content"])
            assert "label" not in payload and "rationale_code" not in payload
            assert "limitations" not in payload["evidence"]


def test_stage_output_cannot_skip_schema_or_label_contract():
    assert parse('{"label":"in_scope"}', "route") == ("in_scope", True)
    assert parse('{"label":"in_scope"}', "flat") == ("abstain", False)
    assert parse('{"label":"support"}', "route") == ("abstain", False)
    assert parse('{"label":"support","reason":"x"}', "flat") == ("abstain", False)
    assert parse('{"label":[]}', "polarity") == ("abstain", False)


def test_new_screen_cannot_ignore_support_collapse_or_missing_outputs():
    report = {"missing_prediction_count": 0, "structured_output_valid_rate": 1.,
              "per_class": {k: {"recall": 1.} for k in
                            ["support", "contradict", "scope_gap", "irrelevant"]}}
    assert passes(report, {"dev": report})
    report["per_class"]["support"]["recall"] = .5
    assert not passes(report, {"dev": report})
    report["per_class"]["support"]["recall"] = 1.
    report["missing_prediction_count"] = 1
    assert not passes(report, {"dev": report})
