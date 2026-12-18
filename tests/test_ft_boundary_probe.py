import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# ruff: noqa: E402
from experiments.evidence_relation_classifier.probe_relation_boundary import probes


def test_probe_factor_isolation_and_positive_controls():
    cases = probes()
    assert len(cases) == 96
    assert Counter(c["expected_label"] for c in cases) == {"support": 48, "contradict": 48}
    assert len({c["source_sample_id"] for c in cases}) == 24
    for offset in range(0, len(cases), 4):
        group = cases[offset:offset + 4]
        payload = {c["variant"]: json.loads(c["messages"][1]["content"].split("\n", 1)[1])
                   for c in group}
        original, wording, atomic, both = [payload[k] for k in
                                           ("original", "train_wording", "atomic_claim", "both")]
        assert original["hypothesis"] == wording["hypothesis"]
        assert original["evidence"] == atomic["evidence"]
        assert atomic["hypothesis"] == both["hypothesis"]
        assert wording["evidence"] == both["evidence"]
        for p in payload.values():
            assert "limitations" not in p["evidence"]
            assert "label" not in p
        for key in ("scope", "time_window", "feature", "metric"):
            assert original["hypothesis"][key] == atomic["hypothesis"][key]
