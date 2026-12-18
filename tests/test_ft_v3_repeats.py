import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v3_repeats as repeats  # noqa: E402


def test_repetitions_change_only_seed_and_output_path():
    original = json.loads((repeats.SOURCE / "config.json").read_text())
    for seed in repeats.SEEDS:
        config = repeats.configuration(seed)
        differences = {k for k in original if original[k] != config[k]}
        assert differences == {"seed", "adapter_path"}
        assert config["resume_adapter_file"] is None
        assert config["data"] == original["data"]
    with pytest.raises(ValueError):
        repeats.configuration(1234)


def test_quality_failure_keeps_second_seed_and_blocks_promotion(tmp_path, monkeypatch):
    monkeypatch.setattr(repeats, "ROOT", tmp_path)
    plans = {}
    for seed in repeats.SEEDS:
        directory = tmp_path / str(seed)
        directory.mkdir()
        (directory / "plan.json").write_text("{}")
        plans[str(seed)] = repeats.core.sha256_file(directory / "plan.json")
    (tmp_path / "protocol.json").write_text(json.dumps({"plans": plans}))
    visited = []

    def fake_run(seed):
        visited.append(seed)
        repeats.write(
            tmp_path / str(seed) / "report.json",
            {
                "seed": seed,
                "candidate_gate": seed == repeats.SEEDS[1],
            },
        )

    monkeypatch.setattr(repeats, "run_seed", fake_run)
    repeats.run()
    report = json.loads((tmp_path / "report.json").read_text())
    assert visited == list(repeats.SEEDS)
    assert not report["stability_gate"]
    assert report["new_model_calls"] == 132
    assert report["total_including_original"] == 240
    assert report["heldout_executed"] is False
