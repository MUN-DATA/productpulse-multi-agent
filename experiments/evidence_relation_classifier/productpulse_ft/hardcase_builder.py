from __future__ import annotations

# ruff: noqa: E501
import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .dataset_builder import SCOPE_VARIANTS, _evidence, _iso
from .schema import experiment_root, sha256_file, write_jsonl

HARD_DOMAINS: tuple[tuple[str, str, str, str], ...] = (
    ("payment_retry", "payment recovery rate", "retry token refresh", "identity gateway"),
    ("order_amendment", "amendment completion rate", "inventory revalidation", "pricing cache"),
    ("travel_pass", "pass activation rate", "entitlement hydration", "account migration"),
    ("voice_message", "voice send success rate", "audio upload finalization", "media gateway"),
    ("shared_cart", "shared cart completion rate", "member permission sync", "session service"),
    ("document_scan", "scan completion rate", "page stitching", "camera permission service"),
    ("pickup_switch", "pickup switch success rate", "store eligibility refresh", "location service"),
    ("gift_schedule", "scheduled gift success rate", "delivery window serialization", "time service"),
    ("workspace_invite", "invite acceptance rate", "membership claim", "email routing service"),
    ("offline_map", "offline map completion rate", "tile archive assembly", "storage service"),
    ("device_pairing", "pairing completion rate", "handshake confirmation", "bluetooth gateway"),
)

SPLIT_DOMAIN_INDEXES = {"hard_train": range(0, 8), "hard_dev": range(8, 11)}


def hard_data_dir() -> Path:
    return experiment_root() / "data_v2"


def _surface(split: str, code: str, values: dict[str, str]) -> tuple[str, str]:
    feature = values["feature"].replace("_", " ")
    templates = {
        "hard_train": {
            "exact_mechanism": f"Target sessions reach {values['mechanism']} and fail there during the measured window.",
            "rollback_recovery": f"Removing {feature} is followed by recovery of {values['metric']} in the exact target segment.",
            "stable_exact_scope": f"The exact target segment keeps {values['metric']} inside its pre-release interval.",
            "alternative_upstream_exact_scope": f"The exact target users fail in {values['alternative']} before requests reach {values['mechanism']}.",
            "alternative_upstream_wrong_scope": f"Users on {values['other_platform']} fail in {values['alternative']}; no matching observation covers {values['platform']}.",
            "aggregate_without_target": f"The all-user aggregate is stable but has no breakout for {values['cohort']}.",
            "alternative_outside_window": f"An {values['alternative']} incident ended six weeks before the target observation window.",
            "different_flow_exact_scope": f"The same users show a change in {values['unrelated_metric']}, a separate flow unrelated to {feature}.",
        },
        "hard_dev": {
            "exact_mechanism": f"Trace-linked failures in the requested population stop precisely at {values['mechanism']}.",
            "rollback_recovery": f"Only after the scoped {feature} rollback does {values['metric']} return toward baseline.",
            "stable_exact_scope": f"Confidence bounds for the requested population show no break in {values['metric']}.",
            "alternative_upstream_exact_scope": f"Within the requested population, {values['alternative']} fails first and {values['mechanism']} is never invoked.",
            "alternative_upstream_wrong_scope": f"The upstream {values['alternative']} failure is observed on {values['other_platform']}; the requested {values['platform']} population is unmeasured.",
            "aggregate_without_target": f"A blended series cannot separate {values['cohort']} from larger unaffected cohorts.",
            "alternative_outside_window": f"The upstream {values['alternative']} event does not overlap the hypothesis window.",
            "different_flow_exact_scope": f"A concurrent signal concerns {values['unrelated_metric']} rather than {values['metric']} or {feature}.",
        },
    }
    return templates[split][code], f"{split}-paired-v2:{code}"


def _family_rows(split: str, domain_index: int, variant_index: int) -> list[dict[str, Any]]:
    feature, metric, mechanism, alternative = HARD_DOMAINS[domain_index]
    platform, region, cohort, other_platform, _ = SCOPE_VARIANTS[variant_index]
    unrelated_metric = f"{feature.replace('_', ' ')} help article opens"
    family_id = f"PP-FT-D2-F{domain_index + 1:02d}-{variant_index + 1:02d}"
    base = datetime(2027, 1, 4, tzinfo=timezone.utc) + timedelta(
        days=domain_index * 11 + variant_index
    )
    start, end = base + timedelta(days=2), base + timedelta(days=9)
    collected = end + timedelta(days=1)
    hypothesis = {
        "hypothesis_id": f"{family_id}-H1",
        "text": (
            f"The {feature.replace('_', ' ')} rollout introduced a {mechanism} issue and "
            f"reduced {metric} for {cohort} on {platform} in {region}."
        ),
        "feature": feature,
        "metric": metric,
        "target_scope": {"platform": platform, "region": region, "cohort": cohort},
        "time_window": {"start": _iso(start), "end": _iso(end)},
    }
    values = {
        "feature": feature,
        "metric": metric,
        "mechanism": mechanism,
        "alternative": alternative,
        "platform": platform,
        "other_platform": other_platform,
        "cohort": cohort,
        "unrelated_metric": unrelated_metric,
    }
    specs = (
        ("support", "exact_mechanism", "feedback", feature, metric, platform, region, cohort, start, end),
        ("support", "rollback_recovery", "change", feature, metric, platform, region, cohort, start, end),
        ("contradict", "stable_exact_scope", "behavior", feature, metric, platform, region, cohort, start, end),
        ("contradict", "alternative_upstream_exact_scope", "feedback", feature, metric, platform, region, cohort, start, end),
        ("scope_gap", "alternative_upstream_wrong_scope", "feedback", feature, metric, other_platform, region, cohort, start, end),
        ("scope_gap", "aggregate_without_target", "behavior", feature, metric, platform, region, "all_users", start, end),
        ("irrelevant", "alternative_outside_window", "change", feature, metric, platform, region, cohort, start - timedelta(days=45), start - timedelta(days=44)),
        ("irrelevant", "different_flow_exact_scope", "behavior", "help_center", unrelated_metric, platform, region, cohort, start, end),
    )
    rows: list[dict[str, Any]] = []
    for position, spec in enumerate(specs, start=1):
        label, code, source, ev_feature, ev_metric, ev_platform, ev_region, ev_cohort, ev_start, ev_end = spec
        text, template = _surface(split, code, values)
        rows.append(
            {
                "sample_id": f"{family_id}-P{position:02d}",
                "scenario_family_id": family_id,
                "dataset_id": "PP-FT-D2",
                "split": split,
                "synthetic": True,
                "difficulty": "hard",
                "surface_template_id": template,
                "hypothesis": hypothesis,
                "evidence": _evidence(
                    f"{family_id}-E{position:02d}",
                    source_type=source,
                    text=text,
                    feature=ev_feature,
                    metric=ev_metric,
                    platform=ev_platform,
                    region=ev_region,
                    cohort=ev_cohort,
                    start=ev_start,
                    end=ev_end,
                    collected_at=collected,
                    limitations=["synthetic paired hard case; does not establish causality"],
                ),
                "label": label,
                "rationale_code": code,
            }
        )
    return rows


def build() -> dict[str, list[dict[str, Any]]]:
    outputs = {"hard_train": [], "hard_dev": []}
    for split, indexes in SPLIT_DOMAIN_INDEXES.items():
        for domain_index in indexes:
            for variant_index in range(4):
                outputs[split].extend(_family_rows(split, domain_index, variant_index))
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description="Build PP-FT-D2 paired hard cases.")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    outputs = build()
    if not args.write:
        print(json.dumps({key: len(value) for key, value in outputs.items()}, indent=2))
        return 0
    root = hard_data_dir()
    root.mkdir(parents=True, exist_ok=True)
    files = {}
    for split, rows in outputs.items():
        path = root / f"{split}.jsonl"
        write_jsonl(path, rows)
        files[path.name] = sha256_file(path)
    manifest = {
        "schema_version": "1.0",
        "experiment_id": "productpulse-evidence-relation-hardcases-v0.2",
        "dataset_status": "development",
        "synthetic_data": True,
        "pp_h2_assets_read": False,
        "pp_ft_t_assets_read": False,
        "files_sha256": files,
        "generator_files_sha256": {
            "productpulse_ft/hardcase_builder.py": sha256_file(Path(__file__)),
            "productpulse_ft/schema.py": sha256_file(Path(__file__).with_name("schema.py")),
        },
        "counts": {
            split: {
                "samples": len(rows),
                "families": len({row["scenario_family_id"] for row in rows}),
                "labels": dict(sorted(Counter(row["label"] for row in rows).items())),
            }
            for split, rows in outputs.items()
        },
    }
    (root / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest["counts"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
