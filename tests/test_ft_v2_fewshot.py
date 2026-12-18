import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_fewshot as few  # noqa: E402


def prepared(tmp_path, monkeypatch):
    monkeypatch.setattr(few, "DEST", tmp_path / "run")
    monkeypatch.setattr(few, "fingerprints", lambda: {"test": "offline"})
    few.prepare()
    return json.loads((few.DEST / "plan.json").read_text())


def test_fixed_training_only_examples_and_same_prompt(tmp_path, monkeypatch):
    plan = prepared(tmp_path, monkeypatch)
    assert tuple(d["sample_id"] for d in plan["demos"]) == few.EXAMPLES
    assert {json.loads(d["answer"])["label"] for d in plan["demos"]} == set(few.base.LABELS)
    for row in few.runtime_rows():
        messages = few.messages(row, plan["demos"])
        assert len(messages) == 8
        assert messages[0] == few.base.messages(row)[0]
        assert messages[-1] == few.base.messages(row)[-1]
        assert row["sample_id"] not in json.dumps(messages)
    with pytest.raises(FileExistsError):
        few.prepare()


def test_prepare_never_reads_dev_truth(tmp_path, monkeypatch):
    original = Path.read_text

    def guarded(path, *args, **kwargs):
        assert not (path.name == "dev.jsonl" and path.parent.name == "golden")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded)
    prepared(tmp_path, monkeypatch)


def test_rejects_dev_demonstration(tmp_path, monkeypatch):
    plan = prepared(tmp_path, monkeypatch)
    demos = copy.deepcopy(plan["demos"])
    row = few.runtime_rows()[0]
    demos[0]["sample_id"] = row["sample_id"]
    with pytest.raises(ValueError):
        few.messages(row, demos)
