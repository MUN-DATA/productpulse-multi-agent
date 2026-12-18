import json
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_expanded_prepare as train  # noqa: E402
from experiments.evidence_relation_classifier import v2_expansion as data  # noqa: E402
from experiments.evidence_relation_classifier import v2_transfer as probe  # noqa: E402


def test_balanced_family_split_and_no_gold_in_payload():
    runtime, golden = data.build()
    assert [len(runtime[s]) for s in ("train", "dev")] == [36, 18]
    families = [{r["family"] for r in golden[s]} for s in ("train", "dev")]
    assert not families[0] & families[1]
    for split, n in (("train", 12), ("dev", 6)):
        assert Counter(r["label"] for r in golden[split]) == dict.fromkeys(data.base.LABELS, n)
        for r in runtime[split]:
            payload = json.loads(data.base.messages(r)[1]["content"])
            assert set(payload) == {"claim", "evidence"}
            assert r["sample_id"] not in json.dumps(payload)


def test_asset_creation_is_exclusive(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DEST", tmp_path / "data")
    data.prepare()
    manifest = json.loads((data.DEST / "manifest.json").read_text())
    for name, digest in manifest["files"].items():
        assert data.sha256_file(data.DEST / name) == digest
    with pytest.raises(FileExistsError):
        data.prepare()


def test_probe_same_input_for_zero_and_lora_and_training_only_demos():
    demos = json.loads((probe.few.DEST / "plan.json").read_text())["demos"]
    assert len(probe.rows()) == 18
    for row in probe.rows():
        assert probe.messages(row, "zero", demos) == probe.messages(row, "lora", demos)
        few = probe.messages(row, "few", demos)
        assert few[-1] == probe.messages(row, "zero", demos)[-1]
        assert all(d["sample_id"] != row["sample_id"] for d in demos)
    with pytest.raises(ValueError):
        probe.messages(probe.rows()[0], "unknown", demos)


def test_training_export_does_not_read_dev_or_test(monkeypatch):
    original = Path.read_text

    def guarded(path, *args, **kwargs):
        assert path.name == "train.jsonl"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded)
    rows, provenance = train.export_rows()
    assert len(rows) == len(provenance) == 60
    assert Counter(r["label"] for r in provenance) == dict.fromkeys(data.base.LABELS, 20)
    assert not any("PP-FT2-D-F09" in r["sample_id"] for r in provenance)
    assert all(len(r["messages"]) == 3 for r in rows)
