import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# ruff: noqa: E402
from experiments.evidence_relation_classifier.train_field_ablation import shared_schedule


def test_shared_order_has_full_coverage_and_equal_shapes():
    left = [400, 100, 200, 350, 128, 256, 99, 450]
    right = [n - 20 for n in left]
    first = shared_schedule(left, right)
    assert first == shared_schedule(right, left)
    assert sorted(i for b in first for i in b["indices"]) == list(range(8))
    assert all(max(left[i] for i in b["indices"]) <= b["width"] <= 512 for b in first)


@pytest.mark.parametrize("left,right", [([513]*4, [100]*4), ([100]*3, [100]*3),
                                       ([100]*4, [100]*8)])
def test_schedule_rejects_truncation_and_missing_pairs(left, right):
    with pytest.raises(ValueError):
        shared_schedule(left, right)
