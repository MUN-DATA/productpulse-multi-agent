import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_dev as dev  # noqa: E402


def test_runtime_rows_are_dev_only_without_answers():
    rows = dev.rows()
    assert len(rows) == 12
    assert all(set(r) == {"sample_id", "synthetic", "claim", "evidence"} for r in rows)
    assert {r["sample_id"].split("-P")[0] for r in rows} == {
        f"PP-FT2-D-F{i:02d}" for i in range(9, 13)
    }


def test_fit_gate_and_exclusive_prepare(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.setattr(dev.steps, "DEST", source)
    monkeypatch.setattr(dev, "DEST", tmp_path / "destination")
    monkeypatch.setattr(dev, "config", lambda: {"offline": True})
    (source / "report.json").write_text(json.dumps({"fit_screen_pass": False}))
    with pytest.raises(ValueError):
        dev.prepare()
    assert not dev.DEST.exists()
    (source / "report.json").write_text(json.dumps({"fit_screen_pass": True}))
    dev.prepare()
    with pytest.raises(FileExistsError):
        dev.prepare()
