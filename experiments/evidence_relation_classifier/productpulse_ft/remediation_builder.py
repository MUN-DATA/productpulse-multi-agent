from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path

from .hardcase_builder import HARD_DOMAINS
from .hardcase_builder import build as build_hardcases
from .schema import experiment_root, sha256_file, write_jsonl


def remediation_data_dir() -> Path:
    return experiment_root() / "data_v4"


def build() -> list[dict]:
    """Create train-only paraphrases for two development error families."""

    hard_train = build_hardcases()["hard_train"]
    source = {
        (row["scenario_family_id"], row["rationale_code"]): row
        for row in hard_train
        if row["rationale_code"] in {"exact_mechanism", "stable_exact_scope"}
    }
    rows: list[dict] = []
    for domain_index in range(8):
        _, metric, mechanism, _ = HARD_DOMAINS[domain_index]
        for variant_index in range(4):
            family_id = f"PP-FT-D2-F{domain_index + 1:02d}-{variant_index + 1:02d}"
            support_source = source[(family_id, "exact_mechanism")]
            contradict_source = source[(family_id, "stable_exact_scope")]
            pairs = (
                (
                    support_source,
                    "support",
                    "mechanism_failure_in_scope_a",
                    f"Scoped traces show requests enter {mechanism} and return an error "
                    "inside that step "
                    f"while {metric} declines in the same window.",
                ),
                (
                    support_source,
                    "support",
                    "mechanism_failure_in_scope_b",
                    f"For the requested population, the last successful span is immediately before "
                    f"{mechanism}; the mechanism then fails and the affected sessions abandon.",
                ),
                (
                    contradict_source,
                    "contradict",
                    "stable_metric_in_scope_a",
                    f"The requested population keeps {metric} at its pre-release level "
                    "throughout the "
                    "hypothesis window, with no measurable break.",
                ),
                (
                    contradict_source,
                    "contradict",
                    "stable_metric_in_scope_b",
                    f"Segment-level telemetry for the exact target scope shows {metric} "
                    "overlapping its "
                    "baseline interval during the entire rollout.",
                ),
            )
            for position, (template, label, code, text) in enumerate(pairs, start=1):
                row = copy.deepcopy(template)
                row["sample_id"] = (
                    f"PP-FT-D4-F{domain_index + 1:02d}-"
                    f"{variant_index + 1:02d}-P{position:02d}"
                )
                row["scenario_family_id"] = (
                    f"PP-FT-D4-F{domain_index + 1:02d}-{variant_index + 1:02d}"
                )
                row["dataset_id"] = "PP-FT-D4"
                row["split"] = "remediation_train"
                row["surface_template_id"] = f"remediation-v4:{code}"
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
    root = remediation_data_dir()
    root.mkdir(parents=True, exist_ok=True)
    path = root / "remediation_train.jsonl"
    write_jsonl(path, rows)
    manifest = {
        "dataset_id": "PP-FT-D4",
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
