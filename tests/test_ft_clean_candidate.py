import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# ruff: noqa: E402
from experiments.evidence_relation_classifier import clean_candidate as candidate


def test_preparation_uses_full_training_and_excludes_hints(tmp_path, monkeypatch):
    monkeypatch.setattr(candidate, "DEST", tmp_path / "candidate")
    monkeypatch.setattr(candidate, "asset_hashes", lambda _: {"mock": "sha"})
    candidate.prepare()
    plan = json.loads((candidate.DEST / "plan.json").read_text())
    assert plan["train_samples"] == 1024
    assert plan["train_families"] == 96
    assert plan["dev_samples"] == 288
    config = json.loads((candidate.DEST / "config.json").read_text())
    assert config["resume_adapter_file"] is None
    assert config["iters"] == 256 and config["test"] is False
    for split in ("train", "valid"):
        for row in candidate.read_jsonl(candidate.DEST / f"data/{split}.jsonl"):
            messages = row["messages"]
            payload = json.loads(messages[1]["content"].split("\n", 1)[1])
            assert "limitations" not in payload["evidence"]
            assert "label" not in payload and "rationale_code" not in payload
            assert set(json.loads(messages[2]["content"])) == {"label"}
    with pytest.raises(ValueError, match="reserved"):
        candidate.prepare()
    candidate.validate(plan)
    with (candidate.DEST / "data/train.jsonl").open("a") as handle:
        handle.write("{}\n")
    with pytest.raises(ValueError, match="drift"):
        candidate.validate(plan)
