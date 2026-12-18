import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_expanded_batch as batch  # noqa: E402


def test_partial_rule_does_not_guess_from_prose_or_identity():
    row = copy.deepcopy(batch.runtime_rows()[0][1])
    assert batch.rule(row) == "abstain"
    row["sample_id"] = "answer-supported"
    row["evidence"]["text"] = "unknown missing supported refuted"
    assert batch.rule(row) == "abstain"
    row["claim"]["scope"]["platform"] = "ios"
    row["evidence"]["scope"]["platform"] = "android"
    assert batch.rule(row) == "insufficient"
    row["evidence"]["scope"]["platform"] = "all"
    assert batch.rule(row) == "abstain"


def test_scope_gap_rule_and_nonoverlapping_time():
    row = copy.deepcopy(batch.runtime_rows()[0][1])
    row["evidence"]["window"] = {"start": "2027-01-01T00:00:00Z", "end": "2027-01-02T00:00:00Z"}
    assert batch.rule(row) == "insufficient"
    row["label"] = "supported"
    with pytest.raises(ValueError):
        batch.rule(row)


def test_runtime_and_truth_split_counts():
    from collections import Counter

    assert Counter(s for s, _ in batch.runtime_rows()) == {"train": 60, "old": 12, "new": 18}
    assert {s: len(r) for s, r in batch.truth_rows().items()} == {"train": 60, "old": 12, "new": 18}


def test_gate_cannot_hide_class_collapse_or_bad_fit():
    reports = {
        s: {
            "missing": 0,
            "valid": n,
            "pairs": n,
            "correct": n,
            "macro_f1": 0.9,
            "per_class": {label: {"recall": 0.8} for label in batch.base.LABELS},
        }
        for s, n in (("train", 60), ("old", 12), ("new", 18))
    }
    baselines = {"old": 0.33, "new": 0.5}
    assert batch.gate(reports, baselines)
    reports["new"]["per_class"]["supported"]["recall"] = 0.33
    assert not batch.gate(reports, baselines)
    reports["new"]["per_class"]["supported"]["recall"] = 0.8
    reports["train"]["correct"] = 54
    assert not batch.gate(reports, baselines)


def test_timeout_preserves_failure_and_does_not_start_inference(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, "ROOT", tmp_path)
    (tmp_path / "plan.json").write_text("{}")
    monkeypatch.setattr(
        batch, "validate", lambda: {"seeds": [20261120], "train_timeout": 1, "inference_timeout": 1}
    )
    calls = []

    def timeout(command, **kwargs):
        calls.append(command)
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(batch.subprocess, "run", timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        batch.run(20261120)
    assert len(calls) == 1
    records = [
        json.loads(line) for line in (tmp_path / "20261120/batch.jsonl").read_text().splitlines()
    ]
    assert records[-1]["status"] == "failed"
    assert not (tmp_path / "20261120/batch.jsonl.run/completed.json").exists()


def test_previous_seed_failure_blocks_next_before_side_effects(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, "ROOT", tmp_path)
    monkeypatch.setattr(batch, "validate", lambda: {"seeds": [20261120, 20261121]})
    (tmp_path / "20261120").mkdir()
    (tmp_path / "20261120/report.json").write_text('{"gate_pass": false}')
    with pytest.raises(ValueError, match="earlier seed failed"):
        batch.run(20261121)
    assert not (tmp_path / "20261121").exists()
