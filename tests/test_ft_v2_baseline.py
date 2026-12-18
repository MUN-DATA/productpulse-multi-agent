import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_baseline as baseline  # noqa: E402
from experiments.evidence_relation_classifier.v2_score import score  # noqa: E402


def test_runtime_only_inputs_and_stable_prompt():
    rows = baseline.rows()
    assert len(rows) == 36
    for _, row in rows:
        messages = baseline.messages(row)
        assert messages[0]["content"] == baseline.PROMPT
        assert set(json.loads(messages[1]["content"])) == {"claim", "evidence"}
        assert row["sample_id"] not in messages[1]["content"]


@pytest.mark.parametrize("key", ["label", "reason_code", "limitations"])
def test_nested_truth_rejected(key):
    row = copy.deepcopy(baseline.rows()[0][1])
    row["evidence"][key] = "answer"
    with pytest.raises(ValueError):
        baseline.messages(row)


@pytest.mark.parametrize(
    "raw",
    [
        "support",
        '{"label":"support"}',
        '{"label":"refuted","reason":"x"}',
        '{"label":[]}',
        "null",
        "```json\n{}\n```",
    ],
)
def test_invalid_output_abstains(raw):
    assert baseline.parse(raw) == "abstain"


def test_three_valid_labels():
    for label in baseline.LABELS:
        assert baseline.parse(json.dumps({"label": label})) == label


def test_scoring_preserves_missing_and_invalid_denominators():
    truth = [{"sample_id": str(i), "label": label} for i, label in enumerate(baseline.LABELS)]
    result = score(
        truth, [{"sample_id": "0", "label": "supported"}, {"sample_id": "1", "label": "abstain"}]
    )
    assert result["pairs"] == 3 and result["missing"] == 1
    assert result["correct"] == result["valid"] == 1
    assert result["macro_f1"] == pytest.approx(1 / 3)
    assert result["per_class"]["refuted"]["recall"] == 0


def test_scoring_rejects_repeated_predictions():
    truth = [{"sample_id": "0", "label": "supported"}]
    with pytest.raises(ValueError):
        score(truth, truth * 2)
