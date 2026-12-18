import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v3_relation_data as data  # noqa: E402


def test_labels_balanced_families_isolated_and_reorders_equivalent():
    runtime, golden = data.records()
    assert {s: Counter(r["label"] for r in rows) for s, rows in golden.items()} == {
        "train": {"supported": 8, "refuted": 8, "insufficient": 8},
        "dev": {"supported": 4, "refuted": 4, "insufficient": 4},
    }
    assert not {r["family"] for r in golden["train"]} & {
        r["family"] for r in golden["dev"]
    }
    for split in runtime:
        by_id = {r["sample_id"]: r for r in runtime[split]}
        for key in {r["pair_key"] for r in golden[split]}:
            pair = [r for r in golden[split] if r["pair_key"] == key]
            assert len(pair) == 2 and {r["order"] for r in pair} == {"forward", "reverse"}
            a, b = [by_id[r["sample_id"]] for r in pair]
            assert a["claim"] == b["claim"]
            assert Counter(a["evidence"]["text"].split()) == Counter(
                b["evidence"]["text"].split()
            )
            assert a["evidence"]["text"] != b["evidence"]["text"]
        for row in runtime[split]:
            payload = data.core.messages(row)[-1]["content"]
            assert '"label"' not in payload and '"pair_key"' not in payload
            assert row["sample_id"] not in payload


def test_priority_counterfactual_has_same_words_but_opposite_relationship():
    for _, name, _, variants in data.FAMILIES:
        if name not in ("routing_priority", "certificate_supersession"):
            continue
        positive, negative, unknown = variants
        assert positive[0] == "supported" and negative[0] == "refuted"
        assert Counter(re.findall(r"[a-z]+", " ".join(positive[1]).lower())) == Counter(
            re.findall(r"[a-z]+", " ".join(negative[1]).lower())
        )
        assert unknown[0] == "insufficient"
