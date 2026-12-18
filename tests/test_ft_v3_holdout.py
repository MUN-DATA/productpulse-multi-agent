import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v3_holdout as holdout  # noqa: E402
from experiments.evidence_relation_classifier.v3_holdout_catalog import FAMILIES  # noqa: E402


def test_catalog_identity_balance_and_no_exact_existing_text():
    assert len(FAMILIES) == len({f[0] for f in FAMILIES}) == 12
    old = {
        holdout.normalized(r["claim"]["text"] + " " + r["evidence"]["text"])
        for _, r in holdout.core.assets.runtime_rows()
    }
    combined = [
        holdout.normalized(claim + " " + evidence)
        for _, claim, variants, _ in FAMILIES
        for evidence in variants
    ]
    assert len(combined) == len(set(combined)) == 36
    assert not set(combined) & old
    assert all(len(f[2]) == 3 and f[3] for f in FAMILIES)


def test_failed_stability_gate_blocks_before_runtime_or_model_load(tmp_path, monkeypatch):
    monkeypatch.setattr(holdout, "DATA", tmp_path)
    monkeypatch.setattr(holdout.repeats, "ROOT", tmp_path)
    monkeypatch.setattr(holdout.core, "environment", lambda: {})
    monkeypatch.setattr(holdout.core, "asset_hashes", lambda _: {})
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {
                "hashes": {},
                "environment": {},
                "model": {},
            }
        )
    )
    (tmp_path / "report.json").write_text('{"stability_gate": false}')
    with pytest.raises(ValueError, match="three-seed gate failed"):
        holdout.preflight()


def test_drift_blocks_before_reading_golden(tmp_path, monkeypatch):
    monkeypatch.setattr(holdout, "DATA", tmp_path)
    asset = tmp_path / "runtime.jsonl"
    asset.write_text("changed")
    (tmp_path / "manifest.json").write_text(json.dumps({"hashes": {str(asset): "wrong"}}))
    with pytest.raises(ValueError, match="asset drift"):
        holdout.score()
