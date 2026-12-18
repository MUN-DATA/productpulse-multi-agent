import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v2_atomic as v2  # noqa: E402


def test_draft_counts_and_group_split():
    runtime, truth = v2.build()
    report = v2.audit(runtime, truth)
    assert (report["pairs"], report["train_pairs"], report["dev_pairs"]) == (36, 24, 12)
    assert report["families"] == 12
    assert report["semantic_near_duplicate_review"].startswith("pending")
    for split in runtime:
        for start in range(0, len(runtime[split]), 3):
            group = runtime[split][start : start + 3]
            assert group[0]["claim"] == group[1]["claim"] == group[2]["claim"]
            assert {g["label"] for g in truth[split][start : start + 3]} == set(v2.LABELS)


@pytest.mark.parametrize("location", ["top", "claim", "evidence", "scope", "window"])
def test_golden_injection_rejected(location):
    runtime, _ = v2.build()
    row = copy.deepcopy(runtime["train"][0])
    target = (
        row
        if location == "top"
        else (row[location] if location in ("claim", "evidence") else row["evidence"][location])
    )
    target["label"] = "supported"
    with pytest.raises(ValueError):
        v2.payload(row)


def test_model_payload_excludes_identity_and_truth():
    runtime, _ = v2.build()
    encoded = json.dumps(v2.payload(runtime["train"][0]))
    assert "PP-FT2" not in encoded
    assert "label" not in encoded
    assert "reason_code" not in encoded


def test_duplicate_and_family_overlap_rejected():
    runtime, truth = v2.build()
    runtime["train"][1]["evidence"] = copy.deepcopy(runtime["train"][0]["evidence"])
    with pytest.raises(ValueError, match="duplicate payload"):
        v2.audit(runtime, truth)
    runtime, truth = v2.build()
    truth["dev"][0]["family"] = truth["train"][0]["family"]
    with pytest.raises(ValueError, match="family overlap"):
        v2.audit(runtime, truth)


def test_exclusive_write_blank_packet_and_hashes(tmp_path, monkeypatch):
    root = tmp_path / "draft"
    monkeypatch.setattr(v2, "ROOT", root)
    v2.write()
    manifest = json.loads((root / "manifest.json").read_text())
    for name, expected in manifest["files_sha256"].items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == expected
    packet = json.loads((root / "review_packet.json").read_text())
    assert len(packet) == 36
    assert all(r["reviewer_label"] is None and r["ambiguity"] is None for r in packet)
    assert all("reason_code" not in r and "label" not in r for r in packet)
    with pytest.raises(ValueError, match="already exists"):
        v2.write()
