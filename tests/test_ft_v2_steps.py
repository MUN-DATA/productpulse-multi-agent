import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_steps as steps  # noqa: E402


def test_only_steps_and_destination_change(tmp_path, monkeypatch):
    monkeypatch.setattr(steps, "DEST", tmp_path / "run")
    monkeypatch.setattr(
        steps.fit, "validate", lambda: {"hashes": {}, "inference_timeout_seconds": 300}
    )
    steps.prepare()
    old = json.loads((steps.ORIGINAL / "config.json").read_text())
    new = json.loads((steps.DEST / "config.json").read_text())
    assert {k for k in old if old[k] != new[k]} == {"iters", "adapter_path"}
    assert new["iters"] == 72 and new["resume_adapter_file"] is None
    assert new["data"] == old["data"]
    with pytest.raises(FileExistsError):
        steps.prepare()
