import json
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v3_semantic as experiment  # noqa: E402


def test_no_cases_dropped_by_routing_and_no_fact_label_in_model_context():
    counts = Counter()
    families = {"train": set(), "dev": set()}
    for split, row in experiment.assets.runtime_rows():
        route = experiment.boundary.decide(row)
        counts[(split, route["route"])] += 1
        if route["route"] == "semantic":
            families["train" if split == "train" else "dev"].add(
                row["sample_id"].rsplit("-P", 1)[0]
            )
            msg = experiment.messages(row)
            assert set(json.loads(msg[-1]["content"])) == {"claim", "evidence"}
            assert row["sample_id"] not in msg[-1]["content"]
    assert sum(counts.values()) == 90
    assert counts[("train", "semantic")] == 45
    assert counts[("old", "semantic")] + counts[("new", "semantic")] == 21
    assert not families["train"] & families["dev"]


def test_fewshot_and_zero_receive_same_task_and_target():
    demos = json.loads((experiment.few.DEST / "plan.json").read_text())["demos"]
    row = experiment.assets.runtime_rows()[0][1]
    assert experiment.messages(row)[0] == experiment.messages(row, demos)[0]
    assert experiment.messages(row)[-1] == experiment.messages(row, demos)[-1]


def test_incomplete_journal_is_not_a_result(tmp_path, monkeypatch):
    monkeypatch.setattr(experiment, "ROOT", tmp_path)
    (tmp_path / "lora.jsonl").write_text('{"status":"started"}\n')
    (tmp_path / "lora.jsonl.run").mkdir()
    with pytest.raises(FileNotFoundError):
        experiment.read_journal("lora", 66)
