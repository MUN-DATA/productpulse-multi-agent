import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# ruff: noqa: E402
from experiments.evidence_relation_classifier.audit_development import build_report
from experiments.evidence_relation_classifier.productpulse_ft.predict_local import _messages


def test_ablation_changes_only_limitations_and_does_not_mutate():
    from experiments.evidence_relation_classifier.productpulse_ft.schema import (
        experiment_root,
        load_jsonl,
    )
    row = load_jsonl(experiment_root() / "data/dev.jsonl")[0]
    original = json.dumps(row, sort_keys=True)
    keep = _messages(row, few_shot=True)
    remove = _messages(row, few_shot=True, limitations_profile="remove")
    assert keep[:-1] == remove[:-1]
    prefix, payload = keep[-1]["content"].split("\n", 1)
    other_prefix, other = remove[-1]["content"].split("\n", 1)
    payload, other = json.loads(payload), json.loads(other)
    del payload["evidence"]["limitations"]
    assert prefix == other_prefix and payload == other
    assert json.dumps(row, sort_keys=True) == original


def test_ancestry_and_replay_audit():
    report = build_report()
    assert len(report["full_train"]["families"]) == 64
    assert len(report["historical_replay"]["families"]) == 22
    assert len(report["augmentation_ancestry"]) == 256
    assert all(r["source_family_id"].startswith("PP-FT-D2-")
               for r in report["augmentation_ancestry"])


@pytest.mark.parametrize("runner", ["predict_mlx", "predict_local"])
def test_heldout_fails_before_model_loading(runner, tmp_path):
    args = [sys.executable, "-m",
            f"experiments.evidence_relation_classifier.productpulse_ft.{runner}",
            "--model", "/nonexistent-model", "--split", "test",
            "--output", str(tmp_path / "output.jsonl")]
    if runner == "predict_local":
        args += ["--revision", "unused"]
    result = subprocess.run(args, capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert "gate" in result.stderr.lower()
    assert not (tmp_path / "output.jsonl").exists()


def test_process_kill_preserves_flushed_prediction_and_blocks_overwrite(tmp_path):
    output = tmp_path / "output.jsonl"
    code = """
import sys, time
from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord
r = RunRecord(sys.argv[1], {'model': 'mock'})
r.append({'sample_id': 'saved', 'label': 'support'})
print('ready', flush=True)
time.sleep(30)
"""
    process = subprocess.Popen([sys.executable, "-c", code, str(output)],
                               stdout=subprocess.PIPE, text=True)
    try:
        import select
        ready, _, _ = select.select([process.stdout], [], [], 10)
        assert ready and process.stdout.readline().strip() == "ready"
        process.kill()
        process.wait(timeout=5)
        assert json.loads(output.read_text())["sample_id"] == "saved"
        assert not Path(str(output) + ".run/completed.json").exists()
        from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord
        with pytest.raises(FileExistsError):
            RunRecord(output, {})
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
