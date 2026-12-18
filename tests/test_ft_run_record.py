import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# ruff: noqa: E402
from experiments.evidence_relation_classifier.productpulse_ft.metrics import classification_report
from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord


def test_interrupted_run_keeps_rows_and_cannot_be_overwritten(tmp_path):
    output = tmp_path / "predictions.jsonl"
    record = RunRecord(output, {"model": "mock"})
    record.append({"sample_id": "a"})
    assert json.loads(output.read_text()) == {"sample_id": "a"}
    assert not (record.directory / "completed.json").exists()
    with pytest.raises(FileExistsError):
        RunRecord(output, {})
    assert json.loads(output.read_text()) == {"sample_id": "a"}
    record.complete()
    assert json.loads((record.directory / "completed.json").read_text())["predictions"] == 1


def test_existing_output_without_manifest_is_preserved(tmp_path):
    output = tmp_path / "old.jsonl"
    output.write_text("historical")
    with pytest.raises(FileExistsError):
        RunRecord(output, {})
    assert output.read_text() == "historical"


@pytest.mark.parametrize("duplicate_gold", [True, False])
def test_duplicate_ids_are_rejected(duplicate_gold):
    row = {"sample_id": "a", "label": "support"}
    with pytest.raises(ValueError, match="duplicate"):
        classification_report(
            [row, row] if duplicate_gold else [row], [row] if duplicate_gold else [row, row]
        )


def test_missing_and_unknown_predictions_and_explicit_validity():
    gold = [{"sample_id": "a", "label": "support"}, {"sample_id": "b", "label": "support"}]
    report = classification_report(gold, [gold[0]])
    assert report["missing_prediction_count"] == 1
    assert report["per_class"]["support"]["recall"] == 0.5
    assert report["structured_output_valid_rate"] == 0
    with pytest.raises(ValueError, match="unknown"):
        classification_report(gold, [{"sample_id": "unknown", "label": "support"}])
