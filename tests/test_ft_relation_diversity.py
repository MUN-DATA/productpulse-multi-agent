import copy
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# ruff: noqa: E402
from experiments.evidence_relation_classifier.productpulse_ft.predict_local import _messages
from experiments.evidence_relation_classifier.relation_diversity import build


def test_replacements_preserve_budget_labels_scope_and_lineage():
    original, rewritten, ancestry = build()
    assert len(original) == len(rewritten) == 1024
    assert Counter(r["label"] for r in rewritten) == dict.fromkeys(
        ["support", "contradict", "scope_gap", "irrelevant"], 256)
    assert len({r["scenario_family_id"] for r in rewritten}) == 96
    assert len(ancestry) == 352
    lineage = {r["sample_id"]: r for r in ancestry}
    for old, new in zip(original, rewritten, strict=True):
        check = copy.deepcopy(new)
        if new["sample_id"] in lineage:
            assert lineage[new["sample_id"]]["parent_sample_id"] == old["sample_id"]
            assert lineage[new["sample_id"]]["parent_family"] == old["scenario_family_id"]
            assert new["evidence"]["text"] != old["evidence"]["text"]
            for key in ("sample_id", "surface_template_id"):
                check[key] = old[key]
            for key in ("text", "evidence_id"):
                check["evidence"][key] = old["evidence"][key]
        assert check == old
        payload = json.loads(_messages(new, few_shot=False, limitations_profile="remove")
                             [1]["content"].split("\n", 1)[1])
        assert "limitations" not in payload["evidence"]
        assert "label" not in payload and "rationale_code" not in payload


def test_execution_templates_have_both_relations_in_each_family():
    _, _, ancestry = build()
    by_family = defaultdict(set)
    by_template = defaultdict(set)
    for row in ancestry:
        if row["template"].startswith("execution"):
            by_family[row["parent_family"]].add(row["label"])
            by_template[row["template"]].add(row["label"])
    assert len(by_family) == 96
    assert len(by_template) == 8
    assert all(labels == {"support", "contradict"} for labels in by_family.values())
    assert all(labels == {"support", "contradict"} for labels in by_template.values())
