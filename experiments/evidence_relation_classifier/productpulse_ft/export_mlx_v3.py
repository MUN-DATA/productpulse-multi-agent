from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .hardcase_builder import hard_data_dir
from .schema import DatasetPaths, experiment_root, load_jsonl, prompt_messages


def _balanced_replay(rows: list[dict], *, per_label: int) -> list[dict]:
    """Select a deterministic, label-balanced replay slice from development train data."""

    selected: list[dict] = []
    counts: Counter[str] = Counter()
    for row in rows:
        label = row["label"]
        if counts[label] >= per_label:
            continue
        selected.append(row)
        counts[label] += 1
    expected = {label: per_label for label in ("support", "contradict", "scope_gap", "irrelevant")}
    if dict(counts) != expected:
        raise ValueError(f"unable to build balanced replay slice: {dict(counts)}")
    return selected


def _round_robin(left: list[dict], right: list[dict]) -> list[dict]:
    if len(left) != len(right):
        raise ValueError("curriculum sources must have equal size")
    return [row for pair in zip(left, right, strict=True) for row in pair]


def _write(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            messages = [
                *prompt_messages(row),
                {
                    "role": "assistant",
                    "content": json.dumps({"label": row["label"]}, sort_keys=True),
                },
            ]
            handle.write(json.dumps({"messages": messages}, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Export PP-FT-D v0.3 replay curriculum.")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    base = DatasetPaths(experiment_root())
    hard_root = hard_data_dir()
    replay = _balanced_replay(load_jsonl(base.split("train")), per_label=64)
    hard_train = load_jsonl(hard_root / "hard_train.jsonl")
    train = _round_robin(replay, hard_train)
    valid = load_jsonl(base.split("dev")) + load_jsonl(hard_root / "hard_dev.jsonl")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write(args.output_dir / "train.jsonl", train)
    _write(args.output_dir / "valid.jsonl", valid)
    metadata = {
        "dataset_id": "PP-FT-D-v0.3-curriculum",
        "starting_checkpoint": "mlx-seed-20261116-epoch3",
        "base_replay_samples": len(replay),
        "hard_train_samples": len(hard_train),
        "combined_train_samples": len(train),
        "combined_valid_samples": len(valid),
        "test_samples_exported": 0,
        "pp_ft_t_assets_read": False,
        "pp_h2_assets_read": False,
        "train_labels": dict(sorted(Counter(row["label"] for row in train).items())),
    }
    (args.output_dir / "export-metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
