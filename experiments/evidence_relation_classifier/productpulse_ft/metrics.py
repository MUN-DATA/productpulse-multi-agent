from __future__ import annotations

import math
from collections import Counter
from statistics import median
from typing import Any, Iterable

from . import LABELS


def percentile(values: list[float], quantile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * quantile
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] * (upper - index) + ordered[upper] * (index - lower)


def classification_report(
    gold_rows: Iterable[dict[str, Any]], prediction_rows: Iterable[dict[str, Any]]
) -> dict[str, Any]:
    def index_unique(rows):
        indexed = {}
        for row in rows:
            key = row.get("sample_id")
            if not isinstance(key, str) or not key.strip() or key in indexed:
                raise ValueError("missing, invalid or duplicate sample ID")
            indexed[key] = row
        return indexed

    gold = {key: row["label"] for key, row in index_unique(gold_rows).items()}
    if not gold or any(label not in LABELS for label in gold.values()):
        raise ValueError("empty or invalid gold labels")
    predictions = index_unique(prediction_rows)
    unknown_ids = sorted(set(predictions) - set(gold))
    if unknown_ids:
        raise ValueError(f"predictions contain unknown sample IDs: {unknown_ids[:5]}")

    confusion = {actual: Counter() for actual in LABELS}
    invalid = 0
    abstained = 0
    structured_valid = 0
    latencies: list[float] = []
    covered = 0
    covered_correct = 0
    for sample_id, actual in gold.items():
        row = predictions.get(sample_id)
        predicted = None if row is None else row.get("label")
        if row is not None and predicted in LABELS and row.get("structured_output_valid") is True:
            structured_valid += 1
        if row is not None and isinstance(row.get("latency_ms"), (int, float)):
            latencies.append(float(row["latency_ms"]))
        if predicted is None or predicted == "abstain":
            abstained += 1
            continue
        if predicted not in LABELS:
            invalid += 1
            continue
        covered += 1
        covered_correct += int(predicted == actual)
        confusion[actual][predicted] += 1

    per_class: dict[str, dict[str, float | int]] = {}
    for label in LABELS:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in LABELS if other != label)
        # Missing, abstained, invalid, and wrongly classified predictions are
        # all false negatives for the actual class.
        actual_support = sum(1 for value in gold.values() if value == label)
        fn = actual_support - tp
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": actual_support,
        }

    macro_f1 = sum(float(per_class[label]["f1"]) for label in LABELS) / len(LABELS)
    total = len(gold)
    return {
        "sample_count": total,
        "missing_prediction_count": len(set(gold) - set(predictions)),
        "covered_count": covered,
        "abstained_count": abstained,
        "invalid_count": invalid,
        "coverage": covered / total if total else 0.0,
        "structured_output_valid_rate": structured_valid / total if total else 0.0,
        "covered_accuracy": covered_correct / covered if covered else 0.0,
        "macro_f1": macro_f1,
        "per_class": per_class,
        "confusion_matrix": {
            actual: {predicted: confusion[actual][predicted] for predicted in LABELS}
            for actual in LABELS
        },
        "latency_ms": {
            "count": len(latencies),
            "p50": median(latencies) if latencies else None,
            "p95": percentile(latencies, 0.95),
        },
    }
