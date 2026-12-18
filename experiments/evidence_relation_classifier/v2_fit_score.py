"""Evaluator-only training replay report; never a held-out metric."""

import json
from pathlib import Path

from experiments.evidence_relation_classifier import v2_fit as fit
from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file
from experiments.evidence_relation_classifier.v2_score import score


def main():
    reports = {}
    for name in ("batch.jsonl", "predictions.jsonl"):
        path = fit.DEST / name
        completed = json.loads(Path(str(path) + ".run/completed.json").read_text())
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        if completed != {"predictions": len(rows), "output_sha256": sha256_file(path)}:
            raise ValueError("incomplete or corrupt journal")
        reports[name] = rows
    predictions = reports["predictions.jsonl"]
    starts = [r["sample_id"] for r in predictions if r["status"] == "started"]
    ends = [r for r in predictions if r["status"] == "finished"]
    if len(starts) != 24 or len(predictions) != 48 or starts != [r["sample_id"] for r in ends]:
        raise ValueError("missing or mismatched predictions")
    truth_path = fit.base.DATA / "golden/train.jsonl"
    truth = [json.loads(line) for line in truth_path.read_text().splitlines()]
    report = score(truth, ends)
    report.update(
        {
            "fit_screen_pass": report["valid"] == 24 and report["correct"] >= 22,
            "generalization_verified": False,
            "test_promoted": False,
            "paid_api_calls": 0,
            "golden_sha256": sha256_file(truth_path),
            "scorer_sha256": sha256_file(Path(__file__)),
            "predictions_sha256": sha256_file(fit.DEST / "predictions.jsonl"),
        }
    )
    RunRecord._write(fit.DEST / "report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
