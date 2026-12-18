from collections import Counter

from experiments.evidence_relation_classifier import v3_binding_probe as probe


def test_balanced_relations_and_order_pairs_do_not_leak_labels():
    runtime, truth = probe.cases()
    assert len(runtime) == len(truth) == 18
    assert len({r["sample_id"] for r in runtime}) == 18
    assert Counter(t["label"] for t in truth) == dict(supported=6, refuted=6, insufficient=6)
    by_id = {r["sample_id"]: r for r in runtime}
    for key in {t["pair_key"] for t in truth}:
        pair = [t for t in truth if t["pair_key"] == key]
        assert len(pair) == 2 and pair[0]["label"] == pair[1]["label"]
        first, second = [by_id[t["sample_id"]] for t in pair]
        assert Counter(first["evidence"]["text"].split()) == Counter(
            second["evidence"]["text"].split()
        )
        assert probe.core.messages(first)[1]["content"] != probe.core.messages(second)[1]["content"]
    for row in runtime:
        assert set(row) == {"sample_id", "synthetic", "claim", "evidence"}
        assert row["sample_id"] not in str(probe.core.messages(row))
