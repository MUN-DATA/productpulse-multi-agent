from __future__ import annotations

import json
from collections import Counter

from . import LABELS
from .hardcase_builder import hard_data_dir
from .schema import DatasetPaths, experiment_root, load_jsonl, normalize_text, sha256_file


def validate() -> dict[str, object]:
    root = hard_data_dir()
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    hard = {split: load_jsonl(root / f"{split}.jsonl") for split in ("hard_train", "hard_dev")}
    base_paths = DatasetPaths(experiment_root())
    base_rows = load_jsonl(base_paths.split("train")) + load_jsonl(base_paths.split("dev"))
    base_families = {row["scenario_family_id"] for row in base_rows}
    base_pairs = {
        normalize_text(row["hypothesis"]["text"] + row["evidence"]["text"])
        for row in base_rows
    }
    owners: dict[str, str] = {}
    pairs = set(base_pairs)
    report = {}
    for split, rows in hard.items():
        labels = Counter(row["label"] for row in rows)
        if set(labels) != set(LABELS) or len(set(labels.values())) != 1:
            raise ValueError(f"{split} is not four-class balanced: {labels}")
        families = {row["scenario_family_id"] for row in rows}
        if families & base_families:
            raise ValueError("hard-case family overlaps PP-FT-D v0.1")
        for family in families:
            previous = owners.setdefault(family, split)
            if previous != split:
                raise ValueError(f"hard-case family leakage: {family}")
        for row in rows:
            pair = normalize_text(row["hypothesis"]["text"] + row["evidence"]["text"])
            if pair in pairs:
                raise ValueError(f"duplicate base/hard normalized pair: {row['sample_id']}")
            pairs.add(pair)
            serialized = json.dumps(row, ensure_ascii=False)
            if "PP-H2-" in serialized or "PP-FT-T" in serialized:
                raise ValueError(f"holdout leakage: {row['sample_id']}")
        report[split] = {
            "samples": len(rows),
            "families": len(families),
            "labels": dict(sorted(labels.items())),
        }
    actual_files = {
        f"{split}.jsonl": sha256_file(root / f"{split}.jsonl") for split in hard
    }
    if actual_files != manifest["files_sha256"]:
        raise ValueError("hard-case file hashes differ from manifest")
    return {
        "status": "passed",
        "base_family_overlap": 0,
        "base_pair_overlap": 0,
        "hard_split_family_overlap": 0,
        "pp_h2_assets_read": False,
        "pp_ft_t_assets_read": False,
        "splits": report,
    }


def main() -> int:
    print(json.dumps(validate(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
