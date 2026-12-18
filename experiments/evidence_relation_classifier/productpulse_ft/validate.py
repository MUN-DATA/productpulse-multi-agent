from __future__ import annotations

import json
from collections import Counter

from . import LABELS
from .schema import DatasetPaths, experiment_root, load_jsonl, normalize_text, sha256_file


def validate(paths: DatasetPaths) -> dict[str, object]:
    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    rows_by_split = {
        split: load_jsonl(paths.split(split)) for split in ("train", "dev", "test", "integration")
    }

    sample_ids: set[str] = set()
    family_owner: dict[str, str] = {}
    template_owner: dict[str, str] = {}
    normalized_pairs: dict[str, str] = {}
    split_report: dict[str, object] = {}
    for split, rows in rows_by_split.items():
        labels = Counter(row["label"] for row in rows)
        if set(labels) != set(LABELS):
            raise ValueError(f"{split} does not contain all labels: {labels}")
        families = {row["scenario_family_id"] for row in rows}
        for family in families:
            owner = family_owner.setdefault(family, split)
            if owner != split:
                raise ValueError(f"scenario family leakage: {family} in {owner} and {split}")
        for row in rows:
            sample_id = row["sample_id"]
            if sample_id in sample_ids:
                raise ValueError(f"duplicate sample ID: {sample_id}")
            sample_ids.add(sample_id)
            if row["split"] != split:
                raise ValueError(f"split field mismatch: {sample_id}")
            template_id = row["surface_template_id"]
            owner = template_owner.setdefault(template_id, split)
            if owner != split:
                raise ValueError(f"surface template leakage: {template_id} in {owner} and {split}")
            pair = normalize_text(row["hypothesis"]["text"] + row["evidence"]["text"])
            previous = normalized_pairs.setdefault(pair, sample_id)
            if previous != sample_id:
                raise ValueError(f"duplicate normalized pair: {previous} and {sample_id}")
            serialized = json.dumps(row, ensure_ascii=False)
            if "PP-H2-" in serialized or "PP-H-" in serialized:
                raise ValueError(f"holdout identifier leakage in {sample_id}")
        split_report[split] = {
            "samples": len(rows),
            "families": len(families),
            "labels": dict(sorted(labels.items())),
        }

    expected_hashes = manifest["files_sha256"]
    actual_hashes = {
        paths.split(split).name: sha256_file(paths.split(split)) for split in rows_by_split
    }
    if expected_hashes != actual_hashes:
        raise ValueError("dataset file hashes differ from manifest")
    generator_files = {
        "productpulse_ft/dataset_builder.py": sha256_file(
            paths.root / "productpulse_ft" / "dataset_builder.py"
        ),
        "productpulse_ft/schema.py": sha256_file(paths.root / "productpulse_ft" / "schema.py"),
    }
    if manifest["generator_files_sha256"] != generator_files:
        raise ValueError("dataset generator hashes differ from manifest")

    expected_counts = manifest["counts"]
    if expected_counts != split_report:
        raise ValueError("manifest counts differ from dataset contents")
    return {
        "status": "passed",
        "pp_h2_assets_read": False,
        "sample_ids_unique": True,
        "scenario_families_disjoint": True,
        "surface_templates_disjoint": True,
        "normalized_pairs_unique": True,
        "manifest_hashes_match": True,
        "generator_hashes_match": True,
        "splits": split_report,
    }


def main() -> int:
    report = validate(DatasetPaths(experiment_root()))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
