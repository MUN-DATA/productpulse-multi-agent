from __future__ import annotations

import argparse
import json
from pathlib import Path

from .hardcase_builder import hard_data_dir
from .schema import DatasetPaths, experiment_root, load_jsonl, prompt_messages


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export combined PP-FT-D v0.2 for MLX-LM.")
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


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
    args = parse_args()
    base = DatasetPaths(experiment_root())
    hard_root = hard_data_dir()
    train = load_jsonl(base.split("train")) + load_jsonl(hard_root / "hard_train.jsonl")
    valid = load_jsonl(base.split("dev")) + load_jsonl(hard_root / "hard_dev.jsonl")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write(args.output_dir / "train.jsonl", train)
    _write(args.output_dir / "valid.jsonl", valid)
    metadata = {
        "dataset_id": "PP-FT-D-v0.2",
        "base_train_samples": 768,
        "hard_train_samples": 256,
        "combined_train_samples": len(train),
        "base_valid_samples": 192,
        "hard_valid_samples": 96,
        "combined_valid_samples": len(valid),
        "test_samples_exported": 0,
    }
    (args.output_dir / "export-metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
