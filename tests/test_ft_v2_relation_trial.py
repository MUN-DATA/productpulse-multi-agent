import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_relation_trial as trial  # noqa: E402


def test_only_twelve_training_observations_change():
    original = trial.ORIGINAL_ROWS()
    treatment = trial.treatment_rows()
    assert len(original) == len(treatment) == 90
    changed = []
    truth = {r["sample_id"]: r["label"] for r in trial.batch.truth_rows()["train"]}
    for (s, before), (t, after) in zip(original, treatment, strict=True):
        assert s == t
        assert before["sample_id"] == after["sample_id"]
        assert before["claim"] == after["claim"]
        assert before["evidence"]["scope"] == after["evidence"]["scope"]
        assert before["evidence"]["window"] == after["evidence"]["window"]
        if before != after:
            assert s == "train"
            changed.append(before["sample_id"])
        if s != "train":
            assert before == after
    assert set(changed) == set(trial.REWRITES)
    assert Counter(truth[k] for k in changed) == dict.fromkeys(trial.batch.base.LABELS, 4)
    assert trial.ORIGINAL_ROWS() == original
