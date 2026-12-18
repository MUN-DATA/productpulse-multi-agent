from __future__ import annotations

import argparse
import json
from pathlib import Path

from .hardcase_builder import hard_data_dir
from .metrics import classification_report
from .schema import DatasetPaths, experiment_root, load_jsonl, read_jsonl


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate PP-FT predictions against a frozen split."
    )
    parser.add_argument(
        "--split", choices=["dev", "test", "integration", "hard_dev"], required=True
    )
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    paths = DatasetPaths(experiment_root())
    gold_path = (
        hard_data_dir() / "hard_dev.jsonl"
        if args.split == "hard_dev"
        else paths.split(args.split)
    )
    report = classification_report(load_jsonl(gold_path), read_jsonl(args.predictions))
    report["split"] = args.split
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
