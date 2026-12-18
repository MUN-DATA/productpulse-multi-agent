"""Evaluator only: reads Golden after inference, never imported by the runtime."""

import json
from collections import Counter
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "outputs/v2-base-diagnostic-20261120"
LABELS = ("supported", "refuted", "insufficient")


def score(truth, predictions):
    ids = {r["sample_id"] for r in truth}
    by_id = {p["sample_id"]: p for p in predictions}
    if len(ids) != len(truth) or len(by_id) != len(predictions) or set(by_id) - ids:
        raise ValueError("duplicate or unexpected identities")
    confusion = Counter(
        (r["label"], by_id.get(r["sample_id"], {}).get("label", "missing")) for r in truth
    )
    classes = {}
    for label in LABELS:
        tp = confusion[label, label]
        actual = sum(n for (a, _), n in confusion.items() if a == label)
        predicted = sum(n for (_, p), n in confusion.items() if p == label)
        precision = tp / predicted if predicted else 0
        recall = tp / actual if actual else 0
        classes[label] = {
            "recall": recall,
            "precision": precision,
            "count": actual,
            "f1": 2 * tp / (actual + predicted) if actual + predicted else 0,
        }
    return {
        "pairs": len(truth),
        "missing": len(ids - set(by_id)),
        "valid": sum(p["label"] in LABELS for p in predictions),
        "correct": sum(confusion[label, label] for label in LABELS),
        "macro_f1": sum(c["f1"] for c in classes.values()) / 3,
        "per_class": classes,
        "confusion": [
            {"truth": a, "prediction": p, "count": n} for (a, p), n in sorted(confusion.items())
        ],
    }


def main():
    calls_path = DEST / "calls.jsonl"
    complete = json.loads((DEST / "calls.jsonl.run/completed.json").read_text())
    calls = [json.loads(line) for line in calls_path.read_text().splitlines()]
    if complete["output_sha256"] != sha256_file(calls_path) or complete["predictions"] != len(
        calls
    ):
        raise ValueError("journal integrity failure")
    predictions = [r for r in calls if r["status"] == "finished"]
    starts = [r for r in calls if r["status"] == "started"]
    if len(starts) != 36 or len(predictions) != 36:
        raise ValueError("incomplete diagnostic")
    if [(r["call"], r["sample_id"]) for r in starts] != [
        (r["call"], r["sample_id"]) for r in predictions
    ]:
        raise ValueError("call identity mismatch")
    reports, hashes, failures = {}, {}, []
    for split in ("train", "dev"):
        path = ROOT / "v2_atomic/golden" / f"{split}.jsonl"
        truth = [json.loads(line) for line in path.read_text().splitlines()]
        subset = [r for r in predictions if r["split"] == split]
        reports[split] = score(truth, subset)
        hashes[split] = sha256_file(path)
        by_id = {r["sample_id"]: r for r in subset}
        for row in truth:
            if by_id[row["sample_id"]]["label"] != row["label"]:
                failures.append({**row, "prediction": by_id[row["sample_id"]]["label"]})
    result = {
        "reports": reports,
        "failures": failures,
        "golden_hashes": hashes,
        "actual_model_calls": len(predictions),
        "paid_api_calls": 0,
        "input_tokens": sum(r["input_tokens"] for r in predictions),
        "output_tokens_reencoded": sum(r["output_tokens_reencoded"] for r in predictions),
        "inference_seconds": sum(r["latency_ms"] for r in predictions) / 1000,
        "journal_sha256": sha256_file(calls_path),
        "scorer_sha256": sha256_file(Path(__file__)),
        "review_method": "Codex-assisted nonblind; no independent human review",
    }
    RunRecord._write(DEST / "report.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
