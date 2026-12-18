import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_regression_probe as probe  # noqa: E402


def test_variants_keep_claim_scope_and_identity_and_positive_controls():
    rows = probe.probes()
    assert len(rows) == 12
    assert Counter(p["variant"] for p in rows) == {
        "original": 4,
        "reordered": 4,
        "explicit_relation": 4,
    }
    originals = {p["row"]["sample_id"]: p["row"] for p in rows if p["variant"] == "original"}
    for p in rows:
        row = p["row"]
        source = originals[row["sample_id"]]
        assert row["claim"] == source["claim"]
        assert row["evidence"]["scope"] == source["evidence"]["scope"]
        assert row["evidence"]["window"] == source["evidence"]["window"]
        payload = json.loads(probe.base.messages(row)[1]["content"])
        assert set(payload) == {"claim", "evidence"}
        assert "label" not in payload
    assert sum(k.endswith("P1") for k in originals) == 2
    assert sum(k.endswith("P2") for k in originals) == 2
