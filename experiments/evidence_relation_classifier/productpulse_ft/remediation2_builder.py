from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path

from .hardcase_builder import HARD_DOMAINS
from .hardcase_builder import build as build_hardcases
from .schema import experiment_root, sha256_file, write_jsonl


def remediation2_data_dir() -> Path:
    return experiment_root() / "data_v5"


def build() -> list[dict]:
    """Create train-only pairs for alternative mechanism versus unrelated flow."""

    hard_train = build_hardcases()["hard_train"]
    source = {
        (row["scenario_family_id"], row["rationale_code"]): row
        for row in hard_train
        if row["rationale_code"]
        in {"alternative_upstream_exact_scope", "different_flow_exact_scope"}
    }
    rows: list[dict] = []
    for domain_index in range(8):
        feature, metric, mechanism, alternative = HARD_DOMAINS[domain_index]
        feature_text = feature.replace("_", " ")
        unrelated_metric = f"{feature_text} help article opens"
        for variant_index in range(4):
            family_id = f"PP-FT-D2-F{domain_index + 1:02d}-{variant_index + 1:02d}"
            contradict_source = source[(family_id, "alternative_upstream_exact_scope")]
            irrelevant_source = source[(family_id, "different_flow_exact_scope")]
            pairs = (
                (
                    contradict_source,
                    "contradict",
                    "alternative_mechanism_a",
                    f"In the exact target population, failures occur in {alternative} before "
                    f"requests ever execute the claimed {mechanism} step.",
                ),
                (
                    contradict_source,
                    "contradict",
                    "alternative_mechanism_b",
                    f"Target-session traces identify {alternative}, not {mechanism}, as the first "
                    f"failing dependency associated with the decline in {metric}.",
                ),
                (
                    irrelevant_source,
                    "irrelevant",
                    "unrelated_flow_a",
                    f"The target users opened more help articles about {feature_text}; this record "
                    f"does not measure {metric} or execute the investigated flow.",
                ),
                (
                    irrelevant_source,
                    "irrelevant",
                    "unrelated_flow_b",
                    f"A concurrent change affects {unrelated_metric}, which has no dependency on "
                    f"{feature_text}, {mechanism}, or the target outcome.",
                ),
            )
            for position, (template, label, code, text) in enumerate(pairs, start=1):
                row = copy.deepcopy(template)
                row["sample_id"] = (
                    f"PP-FT-D5-F{domain_index + 1:02d}-"
                    f"{variant_index + 1:02d}-P{position:02d}"
                )
                row["scenario_family_id"] = (
                    f"PP-FT-D5-F{domain_index + 1:02d}-{variant_index + 1:02d}"
                )
                row["dataset_id"] = "PP-FT-D5"
                row["split"] = "remediation2_train"
                row["surface_template_id"] = f"remediation-v5:{code}"
                row["label"] = label
                row["rationale_code"] = code
                row["evidence"]["evidence_id"] = f"{row['sample_id']}-E1"
                row["evidence"]["text"] = text
                row["evidence"]["limitations"] = [
                    "synthetic development remediation; does not establish causality"
                ]
                rows.append(row)
    return rows


def main() -> int:
    rows = build()
    root = remediation2_data_dir()
    root.mkdir(parents=True, exist_ok=True)
    path = root / "remediation2_train.jsonl"
    write_jsonl(path, rows)
    manifest = {
        "dataset_id": "PP-FT-D5",
        "status": "development_remediation",
        "samples": len(rows),
        "families": len({row["scenario_family_id"] for row in rows}),
        "labels": dict(sorted(Counter(row["label"] for row in rows).items())),
        "pp_ft_t_assets_read": False,
        "pp_h2_assets_read": False,
        "files_sha256": {path.name: sha256_file(path)},
    }
    (root / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
