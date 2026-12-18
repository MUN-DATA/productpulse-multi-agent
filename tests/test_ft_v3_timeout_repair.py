import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v3_timeout_repair as repair  # noqa: E402


def test_repair_changes_only_seed_save_frequency_and_destination():
    original = json.loads((repair.repeats.SOURCE / "config.json").read_text())
    for seed in repair.repeats.SEEDS:
        changed = repair.configuration(seed)
        assert {k for k in original if original[k] != changed[k]} == {
            "seed",
            "save_every",
            "adapter_path",
        }
        assert changed["iters"] == 180
        assert changed["save_every"] == 30
        assert changed["resume_adapter_file"] is None
    assert repair.TRAIN_TIMEOUT == 3600


def test_intermediate_checkpoint_cannot_be_used_as_final(tmp_path):
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    (adapter / "adapters.safetensors").write_bytes(b"intermediate")
    (adapter / "0000150_adapters.safetensors").write_bytes(b"intermediate")
    with pytest.raises(ValueError, match="180-step"):
        repair.verify_final_weights(tmp_path)
    (adapter / "0000180_adapters.safetensors").write_bytes(b"final")
    with pytest.raises(ValueError, match="mismatch"):
        repair.verify_final_weights(tmp_path)
    (adapter / "adapters.safetensors").write_bytes(b"final")
    repair.verify_final_weights(tmp_path)


def test_training_timeout_is_recorded_without_inference_or_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(repair, "ROOT", tmp_path)
    monkeypatch.setattr(repair.core, "ROOT", tmp_path)
    monkeypatch.setattr(
        repair.core,
        "validate",
        lambda: {
            "train_timeout": 3600,
            "inference_timeout": 600,
        },
    )
    directory = tmp_path / str(repair.repeats.SEEDS[0])
    directory.mkdir()
    calls = []

    def timeout(command, **kwargs):
        calls.append((command, kwargs["timeout"]))
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(repair.subprocess, "run", timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        repair.run_seed(repair.repeats.SEEDS[0])
    assert len(calls) == 1 and calls[0][1] == 3600
    records = [json.loads(s) for s in (directory / "batch.jsonl").read_text().splitlines()]
    assert records[-1]["status"] == "failed"
    assert not (directory / "infer.log").exists()
