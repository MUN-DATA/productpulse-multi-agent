import json
import subprocess

import pytest

from experiments.evidence_relation_classifier import v3_balanced_trial as trial


def test_only_adapter_path_changes_in_model_configuration():
    original = json.loads((trial.SOURCE / "augmented/config.json").read_text())
    updated = trial.configuration()
    assert {k for k in original if original[k] != updated[k]} == {"adapter_path"}
    assert updated["iters"] == 180 and updated["seed"] == 20261120
    assert updated["resume_adapter_file"] is None


def test_training_timeout_stops_before_inference(tmp_path, monkeypatch):
    monkeypatch.setattr(trial, "ROOT", tmp_path)
    (tmp_path / "balanced").mkdir()
    (tmp_path / "plan.json").write_text("{}")
    monkeypatch.setattr(trial, "validate", lambda: dict(train_timeout=3600, infer_timeout=900))
    called = []

    def fail(command, **kwargs):
        called.append(command)
        assert kwargs["timeout"] == 3600
        raise subprocess.TimeoutExpired(command, 3600)

    monkeypatch.setattr(trial.subprocess, "run", fail)
    with pytest.raises(subprocess.TimeoutExpired):
        trial.run()
    assert len(called) == 1
    assert "balanced_lora" in called[0][3]
    rows = [json.loads(s) for s in (tmp_path / "batch.jsonl").read_text().splitlines()]
    assert rows[-1]["status"] == "failed"
    assert not (tmp_path / "batch.jsonl.run/completed.json").exists()
