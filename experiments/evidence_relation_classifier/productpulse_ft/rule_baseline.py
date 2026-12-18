from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from .metrics import classification_report
from .schema import DatasetPaths, experiment_root, load_jsonl, write_jsonl


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _overlaps(left: dict[str, str], right: dict[str, str]) -> bool:
    return _timestamp(left["start"]) <= _timestamp(right["end"]) and _timestamp(
        right["start"]
    ) <= _timestamp(left["end"])


def classify(row: dict[str, Any]) -> tuple[str, str]:
    hypothesis = row["hypothesis"]
    evidence = row["evidence"]
    if evidence["feature"] != hypothesis["feature"] or evidence["metric"] != hypothesis["metric"]:
        return "irrelevant", "structured_feature_or_metric_mismatch"
    if not _overlaps(hypothesis["time_window"], evidence["event_time"]):
        return "irrelevant", "structured_time_window_mismatch"
    target = hypothesis["target_scope"]
    scope = evidence["scope"]
    if any(target[name] != scope[name] for name in ("platform", "region", "cohort")):
        return "scope_gap", "structured_scope_mismatch"

    text = evidence["text"].lower()
    contradiction_markers = (
        "stayed within",
        "not the",
        "did not recover",
        "remained near baseline",
    )
    if any(marker in text for marker in contradiction_markers):
        return "contradict", "same_scope_negative_signal"
    return "support", "same_scope_aligned_signal"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the deterministic PP-FT rule baseline.")
    parser.add_argument("--split", choices=["train", "dev", "test", "integration"], default="test")
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    paths = DatasetPaths(experiment_root())
    rows = load_jsonl(paths.split(args.split))
    predictions: list[dict[str, Any]] = []
    for row in rows:
        started = time.perf_counter()
        label, reason = classify(row)
        predictions.append(
            {
                "sample_id": row["sample_id"],
                "label": label,
                "structured_output_valid": True,
                "reason_code": reason,
                "latency_ms": (time.perf_counter() - started) * 1000,
            }
        )
    output = args.output or paths.data / "baselines" / f"rule-{args.split}.jsonl"
    write_jsonl(output, predictions)
    report = classification_report(rows, predictions)
    report.update({"baseline": "deterministic_rule_v0.1", "split": args.split})
    report_path = output.with_suffix(".report.json")
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
