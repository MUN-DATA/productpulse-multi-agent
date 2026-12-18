import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_fit as fit  # noqa: E402


def test_fit_export_training_only_and_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(fit, "DEST", tmp_path / "fit")
    monkeypatch.setattr(fit, "asset_hashes", lambda _: {"model": "mock"})
    fit.prepare()
    plan = json.loads((fit.DEST / "plan.json").read_text())
    config = json.loads((fit.DEST / "config.json").read_text())
    rows = [json.loads(line) for line in (fit.DEST / "data/train.jsonl").read_text().splitlines()]
    assert len(rows) == 24
    assert config["iters"] == 24 and config["resume_adapter_file"] is None
    assert plan["training_timeout_seconds"] == 900
    assert all("dev.jsonl" not in p for p in plan["hashes"])
    assert {json.loads(r["messages"][-1]["content"])["label"] for r in rows} == set(fit.base.LABELS)
    assert (fit.DEST / "data/train.jsonl").read_bytes() == (
        fit.DEST / "data/valid.jsonl"
    ).read_bytes()
    fit.validate()
    with pytest.raises(FileExistsError):
        fit.prepare()
    (fit.DEST / "config.json").write_text("{}")
    with pytest.raises(ValueError, match="drift"):
        fit.validate()
