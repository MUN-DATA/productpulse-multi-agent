"""Read development assets only; preserve ancestry without rewriting historical data."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.export_mlx_v3 import _balanced_replay
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    experiment_root,
    load_jsonl,
    sha256_file,
)


def coverage(rows):
    return {
        "samples": len(rows),
        "families": sorted({r["scenario_family_id"] for r in rows}),
        "features": dict(Counter(r["hypothesis"]["feature"] for r in rows)),
        "labels": dict(Counter(r["label"] for r in rows)),
    }


def build_report():
    root = experiment_root()
    paths = [root / "data/train.jsonl", root / "data/dev.jsonl",
             root / "data_v2/hard_train.jsonl", root / "data_v2/hard_dev.jsonl",
             root / "data_v4/remediation_train.jsonl", root / "data_v5/remediation2_train.jsonl"]
    train, dev, hard_train, hard_dev, v4, v5 = [load_jsonl(p) for p in paths]
    replay = _balanced_replay(train, per_label=64)
    parents = {(r["scenario_family_id"], r["rationale_code"]): r for r in hard_train}
    ancestors = []
    for version, rows, codes in [
        ("D4", v4, {"support": "exact_mechanism", "contradict": "stable_exact_scope"}),
        ("D5", v5, {"contradict": "alternative_upstream_exact_scope",
                    "irrelevant": "different_flow_exact_scope"}),
    ]:
        for row in rows:
            family = row["scenario_family_id"].replace(version, "D2")
            parent = parents[(family, codes[row["label"]])]
            assert row["hypothesis"] == parent["hypothesis"]
            assert row["evidence"]["scope"] == parent["evidence"]["scope"]
            ancestors.append({"sample_id": row["sample_id"],
                              "source_sample_id": parent["sample_id"],
                              "source_family_id": family,
                              "transformation": (
                                  "training paraphrase; text and limitations replaced"
                              ),
                              })
    shortcuts = {}
    for name, rows in [("train", train), ("dev", dev),
                       ("hard_train", hard_train), ("hard_dev", hard_dev)]:
        groups = defaultdict(Counter)
        for row in rows:
            groups[json.dumps(row["evidence"]["limitations"], sort_keys=True)][row["label"]] += 1
        shortcuts[name] = {key: dict(value) for key, value in groups.items()}
    return {
        "files_sha256": {str(p.relative_to(root)): sha256_file(p) for p in paths},
        "full_train": coverage(train), "historical_replay": coverage(replay),
        "uncovered_train_families": sorted(set(coverage(train)["families"]) -
                                          set(coverage(replay)["families"])),
        "augmentation_ancestry": ancestors,
        "ancestry_method": "reconstructed from builder mapping; hypothesis and scope verified",
        "limitations_label_counts": shortcuts,
        "heldout_assets_read": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = build_report()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    print(json.dumps({"train_families": len(report["full_train"]["families"]),
                      "replay_families": len(report["historical_replay"]["families"]),
                      "replay_features": report["historical_replay"]["features"],
                      "ancestry_records": len(report["augmentation_ancestry"])}))
