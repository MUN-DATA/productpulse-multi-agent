import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v3_relation_trial as trial  # noqa: E402


def test_arms_only_change_data_and_output_and_all_partitions_are_disjoint():
    a, b = (trial.config(arm) for arm in trial.ARMS)
    assert {k for k in a if a[k] != b[k]} == {"data", "adapter_path"}
    assert a["iters"] == 180 and a["batch_size"] == 3
    assert a["resume_adapter_file"] is None and a["save_every"] == 30
    rows = trial.rows()
    assert Counter(r["split"] for r in rows) == {
        "old_train": 45,
        "old_dev": 21,
        "new_train": 24,
        "new_dev": 12,
    }
    assert len({r["row"]["sample_id"] for r in rows}) == 102


def test_timeout_stops_before_inference_and_second_arm(tmp_path, monkeypatch):
    monkeypatch.setattr(trial, "ROOT", tmp_path)
    monkeypatch.setattr(trial, "validate", lambda: {"train_timeout": 3600, "infer_timeout": 900})
    (tmp_path / "plan.json").write_text("{}")
    (tmp_path / "control").mkdir()
    calls = []

    def failure(command, **kwargs):
        calls.append(command)
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(trial.subprocess, "run", failure)
    with pytest.raises(subprocess.TimeoutExpired):
        trial.run()
    assert len(calls) == 1
    records = [json.loads(s) for s in (tmp_path / "batch.jsonl").read_text().splitlines()]
    assert records[-1]["status"] == "failed"
    assert not (tmp_path / "report.json").exists()
