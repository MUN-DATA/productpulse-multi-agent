from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .export_mlx_v3 import _balanced_replay, _write
from .remediation2_builder import remediation2_data_dir
from .schema import DatasetPaths, experiment_root, load_jsonl


def main() -> int:
    parser = argparse.ArgumentParser(description="Export PP-FT-D v0.5 final remediation.")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    base = DatasetPaths(experiment_root())
    replay = _balanced_replay(load_jsonl(base.split("train")), per_label=64)
    remediation = load_jsonl(remediation2_data_dir() / "remediation2_train.jsonl")
    train = replay + remediation
    valid = load_jsonl(base.split("dev"))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write(args.output_dir / "train.jsonl", train)
    _write(args.output_dir / "valid.jsonl", valid)
    metadata = {
        "dataset_id": "PP-FT-D-v0.5-final-remediation",
        "starting_checkpoint": "mlx-1.7b-v2-seed-20261117-epoch1",
        "base_replay_samples": len(replay),
        "remediation_samples": len(remediation),
        "combined_train_samples": len(train),
        "validation_samples": len(valid),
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
