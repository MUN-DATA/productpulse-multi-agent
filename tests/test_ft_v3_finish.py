import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v3_finish as finish  # noqa: E402


def test_incomplete_or_failed_batch_never_promotes(tmp_path, monkeypatch):
    monkeypatch.setattr(finish.repeats, "ROOT", tmp_path)
    assert finish.readiness() == "waiting"
    batch = tmp_path / "batch.jsonl"
    batch.write_text('{"status":')
    assert finish.readiness() == "waiting"
    batch.write_text('{"status": "failed"}\n')
    assert finish.readiness() == "engineering_failed"


def test_quality_gate_controls_automatic_followup(tmp_path, monkeypatch):
    monkeypatch.setattr(finish.repeats, "ROOT", tmp_path)
    batch = tmp_path / "batch.jsonl"
    batch.write_text("".join('{"status": "finished"}\n' for _ in range(4)))
    Path(str(batch) + ".run").mkdir()
    finish.repeats.write(
        Path(str(batch) + ".run/completed.json"),
        {
            "predictions": 4,
            "output_sha256": finish.repeats.core.sha256_file(batch),
        },
    )
    for gate, expected in ((False, "quality_failed"), (True, "ready")):
        (tmp_path / "report.json").write_text(json.dumps({"stability_gate": gate}))
        assert finish.readiness() == expected
