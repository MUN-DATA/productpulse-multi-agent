import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v3_relation_baseline as baseline  # noqa: E402


def test_constant_answer_is_consistent_but_fails_relation_pairs():
    _, golden = baseline.data.records()
    truth = golden["dev"]
    pred = [{"sample_id": r["sample_id"], "label": "supported"} for r in truth]
    result = baseline.metrics(truth, pred)
    assert result["order_consistent"] == 6
    assert result["order_both_correct"] == 2
    assert result["relation_both_correct"] == 0
    assert result["per_class"]["insufficient"]["recall"] == 0


def test_perfect_labels_satisfy_both_pair_metrics():
    _, golden = baseline.data.records()
    truth = golden["train"]
    pred = [{"sample_id": r["sample_id"], "label": r["label"]} for r in truth]
    result = baseline.metrics(truth, pred)
    assert result["order_both_correct"] == 12
    assert result["relation_both_correct"] == 8
    with pytest.raises(ValueError, match="duplicate"):
        baseline.metrics(truth, pred + pred[:1])
