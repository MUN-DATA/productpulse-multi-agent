from __future__ import annotations

import argparse
import json
from pathlib import Path

from .schema import DatasetPaths, experiment_root, load_jsonl, prompt_messages


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export PP-FT-D for Apple MLX-LM LoRA.")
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
    paths = DatasetPaths(experiment_root())
    args.output_dir.mkdir(parents=True, exist_ok=True)
    train_rows = load_jsonl(paths.split("train"))
    dev_rows = load_jsonl(paths.split("dev"))
    _write(args.output_dir / "train.jsonl", train_rows)
    _write(args.output_dir / "valid.jsonl", dev_rows)
    metadata = {
        "dataset_id": "PP-FT-D",
        "train_samples": len(train_rows),
        "valid_samples": len(dev_rows),
        "test_samples_exported": 0,
    }
    (args.output_dir / "export-metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
