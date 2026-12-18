from __future__ import annotations

# ruff: noqa: E501
import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .schema import DatasetPaths, experiment_root, sha256_file, write_jsonl

DOMAINS: tuple[tuple[str, str, str, str], ...] = (
    ("checkout_reminder", "checkout completion rate", "reminder overlay", "catalog impressions"),
    ("search_filter", "search-to-detail rate", "filter state reset", "profile saves"),
    ("onboarding_tooltip", "onboarding completion rate", "tooltip focus trap", "invoice exports"),
    ("image_uploader", "upload success rate", "image compression timeout", "wishlist shares"),
    (
        "notification_center",
        "notification open rate",
        "read-state synchronization",
        "address edits",
    ),
    ("address_autofill", "address completion rate", "postal lookup fallback", "video starts"),
    ("coupon_wallet", "coupon redemption rate", "eligibility cache", "support article views"),
    (
        "subscription_pause",
        "pause completion rate",
        "confirmation state loss",
        "search reformulations",
    ),
    (
        "review_composer",
        "review submission rate",
        "draft attachment migration",
        "delivery map opens",
    ),
    (
        "chat_attachment",
        "attachment send success rate",
        "media permission handoff",
        "coupon claims",
    ),
    (
        "delivery_tracker",
        "tracker render success rate",
        "map tile initialization",
        "password resets",
    ),
    ("wishlist_share", "share completion rate", "link permission generation", "invoice downloads"),
    (
        "profile_avatar",
        "avatar update success rate",
        "crop metadata serialization",
        "checkout starts",
    ),
    ("password_reset", "password reset completion rate", "email deep-link routing", "review likes"),
    (
        "invoice_download",
        "invoice download success rate",
        "signed URL expiry",
        "notification dismissals",
    ),
    (
        "accessibility_reader",
        "reader activation rate",
        "focus order regression",
        "delivery reschedules",
    ),
    ("return_portal", "return request completion rate", "reason-code validation", "avatar uploads"),
    ("loyalty_badge", "reward detail open rate", "badge hydration delay", "address searches"),
    ("calendar_sync", "calendar sync success rate", "timezone conversion", "coupon browsing"),
    (
        "live_caption",
        "caption enable success rate",
        "audio-session negotiation",
        "invoice previews",
    ),
    (
        "group_booking",
        "group booking completion rate",
        "participant seat locking",
        "profile searches",
    ),
    ("biometric_login", "login completion rate", "credential fallback routing", "wishlist edits"),
    ("offline_drafts", "draft recovery rate", "local revision merge", "notification opens"),
    (
        "family_controls",
        "control save success rate",
        "guardian scope propagation",
        "review submissions",
    ),
    ("map_clustering", "map interaction completion rate", "cluster expansion", "password changes"),
    (
        "video_chapters",
        "chapter navigation success rate",
        "timestamp index parsing",
        "coupon saves",
    ),
    ("device_transfer", "transfer completion rate", "session token handoff", "return label views"),
    ("team_mentions", "mention delivery rate", "recipient resolution cache", "calendar exports"),
    ("smart_reorder", "reorder completion rate", "variant availability mapping", "caption enables"),
    ("data_export", "export completion rate", "archive job callback", "map zoom events"),
)

SPLIT_DOMAINS = {
    "train": range(0, 16),
    "dev": range(16, 20),
    "test": range(20, 26),
    "integration": range(26, 30),
}

SCOPE_VARIANTS = (
    ("ios", "sg", "new_users", "android", "my"),
    ("android", "my", "returning_users", "web", "sg"),
    ("web", "au", "paid_users", "ios", "nz"),
    ("mobile_web", "nz", "organic_users", "desktop_web", "au"),
)


def _surface_text(
    split: str,
    rationale_code: str,
    default: str,
    *,
    feature: str,
    metric: str,
    mechanism: str,
    unrelated_metric: str,
    platform: str,
    region: str,
    cohort: str,
    other_platform: str,
    other_region: str,
) -> tuple[str, str]:
    """Use split-specific wording instead of copying one template into the test set."""

    if split == "train":
        return default, f"train-a:{rationale_code}"
    feature_text = feature.replace("_", " ")
    templates = {
        "dev": {
            "exact_scope_metric_drop": f"Only the exposed {cohort} segment recorded a break in {metric}; its matched control did not.",
            "mechanism_report_in_scope": f"Session-linked comments place abandonment at {mechanism} for the investigated {platform} users.",
            "rollback_recovery_in_scope": f"Reverting {feature_text} was followed by a return of {metric} toward the earlier band in {region}.",
            "same_scope_metric_stable": f"No meaningful departure in {metric} was measured for the investigated users during exposure.",
            "same_scope_alternative_mechanism": f"The target users locate the failure before {feature_text}, at an upstream connectivity step.",
            "rollback_without_recovery": f"Removing {feature_text} changed neither the level nor trend of {metric} in the target segment.",
            "different_platform": f"A clean {other_platform} result is available, while the affected {platform} population has no equivalent check.",
            "different_region": f"The observation comes from {other_region}; the investigation concerns {region}.",
            "aggregate_without_cohort": f"The overall dashboard is flat but cannot isolate {cohort} from the remaining population.",
            "different_feature_metric": f"A separate experiment changed {unrelated_metric} without touching the investigated flow.",
            "outside_time_window": f"The recorded {feature_text} maintenance predates the anomaly window by roughly one quarter.",
            "unrelated_incident": f"The incident affected finance exports and had no dependency on {feature_text}.",
        },
        "test": {
            "exact_scope_metric_drop": f"Controls held their prior level; the scoped {platform} cohort alone showed a sustained reduction in {metric}.",
            "mechanism_report_in_scope": f"Traceable reports from the target population repeatedly stop at {mechanism}, matching abandonment.",
            "rollback_recovery_in_scope": f"After the target configuration was withdrawn in {region}, {metric} moved back toward baseline.",
            "same_scope_metric_stable": "Confidence bounds for the target segment overlap its pre-release range; the alleged break is absent.",
            "same_scope_alternative_mechanism": f"Scoped reports reproduce an upstream timeout, whereas the claimed {mechanism} step is never reached.",
            "rollback_without_recovery": f"Two post-reversion windows preserve the same {metric} deficit, weakening the rollout explanation.",
            "different_platform": f"Non-reproduction is documented for {other_platform}, not for the investigated {platform} surface.",
            "different_region": f"The available sample represents {other_region}; no scoped evidence covers users in {region}.",
            "aggregate_without_cohort": f"A population-wide series is stable, but it combines {cohort} with larger unaffected groups.",
            "different_feature_metric": f"The signal concerns {unrelated_metric} in another component rather than {metric} in {feature_text}.",
            "outside_time_window": f"This {feature_text} operation ended long before the defined observation period began.",
            "unrelated_incident": f"Finance export freshness degraded, but that service does not participate in {feature_text}.",
        },
        "integration": {
            "exact_scope_metric_drop": f"The scoped series diverges from its holdback immediately after exposure and remains lower for {metric}.",
            "mechanism_report_in_scope": f"Linked tickets identify {mechanism} at the final successful step for the target cohort.",
            "rollback_recovery_in_scope": f"Recovery of {metric} follows removal of the scoped {feature_text} setting.",
            "same_scope_metric_stable": f"Segment-level monitoring detects no deterioration in {metric} throughout the rollout interval.",
            "same_scope_alternative_mechanism": f"Failures occur upstream of {feature_text}; target requests never execute {mechanism}.",
            "rollback_without_recovery": "The target setting is absent after rollback, yet the measured outcome remains depressed.",
            "different_platform": f"Evidence covers {other_platform}; transferring it to {platform} crosses a platform boundary.",
            "different_region": f"Collection is limited to {other_region}, outside the requested {region} population.",
            "aggregate_without_cohort": f"The aggregate omits a cohort breakout, so it cannot resolve the effect on {cohort}.",
            "different_feature_metric": f"The record measures {unrelated_metric}, not an outcome of the claimed mechanism.",
            "outside_time_window": "The event timestamp falls outside the hypothesis window.",
            "unrelated_incident": f"The finance-export path has no shared component with {feature_text}.",
        },
    }
    return templates[split][rationale_code], f"{split}-a:{rationale_code}"


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _evidence(
    evidence_id: str,
    *,
    source_type: str,
    text: str,
    feature: str,
    metric: str,
    platform: str,
    region: str,
    cohort: str,
    start: datetime,
    end: datetime,
    collected_at: datetime,
    limitations: list[str],
) -> dict[str, Any]:
    return {
        "evidence_id": evidence_id,
        "source_type": source_type,
        "text": text,
        "feature": feature,
        "metric": metric,
        "scope": {"platform": platform, "region": region, "cohort": cohort},
        "event_time": {"start": _iso(start), "end": _iso(end)},
        "collected_at": _iso(collected_at),
        "limitations": limitations,
    }


def _family_rows(
    *,
    dataset_id: str,
    split: str,
    domain_index: int,
    variant_index: int,
) -> list[dict[str, Any]]:
    feature, metric, mechanism, unrelated_metric = DOMAINS[domain_index]
    platform, region, cohort, other_platform, other_region = SCOPE_VARIANTS[variant_index]
    family_id = f"{dataset_id}-F{domain_index + 1:02d}-{variant_index + 1:02d}"
    base = datetime(2026, 1, 5, tzinfo=timezone.utc) + timedelta(
        days=domain_index * 9 + variant_index
    )
    observed_start = base + timedelta(days=2)
    observed_end = base + timedelta(days=9)
    collected = observed_end + timedelta(days=1)
    hypothesis = {
        "hypothesis_id": f"{family_id}-H1",
        "text": (
            f"The {feature.replace('_', ' ')} rollout introduced a {mechanism} issue and reduced "
            f"{metric} for {cohort} on {platform} in {region}."
        ),
        "feature": feature,
        "metric": metric,
        "target_scope": {"platform": platform, "region": region, "cohort": cohort},
        "time_window": {"start": _iso(observed_start), "end": _iso(observed_end)},
    }

    specs = [
        (
            "support",
            "exact_scope_metric_drop",
            "behavior",
            f"After exposure, {metric} fell for {cohort} on {platform} in {region}; the control cohort remained near baseline.",
            feature,
            metric,
            platform,
            region,
            cohort,
            observed_start,
            observed_end,
            ["observational comparison; does not alone prove causality"],
        ),
        (
            "support",
            "mechanism_report_in_scope",
            "feedback",
            f"Affected {cohort} in {region} described the {mechanism} immediately before abandoning the flow on {platform}.",
            feature,
            metric,
            platform,
            region,
            cohort,
            observed_start,
            observed_end,
            ["self-reported feedback is not a population estimate"],
        ),
        (
            "support",
            "rollback_recovery_in_scope",
            "change",
            f"The {feature.replace('_', ' ')} configuration was rolled back for {platform} in {region}; {metric} recovered during the next collection interval.",
            feature,
            metric,
            platform,
            region,
            cohort,
            observed_start,
            observed_end,
            ["other changes in the interval remain possible confounders"],
        ),
        (
            "contradict",
            "same_scope_metric_stable",
            "behavior",
            f"Within the target cohort on {platform} in {region}, {metric} stayed within its historical band throughout the rollout window.",
            feature,
            metric,
            platform,
            region,
            cohort,
            observed_start,
            observed_end,
            ["aggregate stability can still hide narrower subsegments"],
        ),
        (
            "contradict",
            "same_scope_alternative_mechanism",
            "feedback",
            f"Reports from {cohort} on {platform} in {region} consistently describe an upstream network timeout, not the {mechanism} behavior.",
            feature,
            metric,
            platform,
            region,
            cohort,
            observed_start,
            observed_end,
            ["feedback volume is limited"],
        ),
        (
            "contradict",
            "rollback_without_recovery",
            "change",
            f"The rollout was disabled for the full target scope, but {metric} did not recover during two subsequent measurement intervals.",
            feature,
            metric,
            platform,
            region,
            cohort,
            observed_start,
            observed_end,
            ["a delayed recovery cannot be excluded"],
        ),
        (
            "scope_gap",
            "different_platform",
            "behavior",
            f"{metric} was stable on {other_platform} in {region} while the investigation targets {platform} users.",
            feature,
            metric,
            other_platform,
            region,
            cohort,
            observed_start,
            observed_end,
            ["platform does not match the target scope"],
        ),
        (
            "scope_gap",
            "different_region",
            "feedback",
            f"Users in {other_region} reported a smooth {feature.replace('_', ' ')} flow, but no equivalent sample was collected in {region}.",
            feature,
            metric,
            platform,
            other_region,
            cohort,
            observed_start,
            observed_end,
            ["region does not match the target scope"],
        ),
        (
            "scope_gap",
            "aggregate_without_cohort",
            "behavior",
            f"The all-user aggregate for {metric} was unchanged; the dashboard did not expose {cohort} separately.",
            feature,
            metric,
            platform,
            region,
            "all_users",
            observed_start,
            observed_end,
            ["aggregation may mask the target cohort"],
        ),
        (
            "irrelevant",
            "different_feature_metric",
            "behavior",
            f"{unrelated_metric} changed on {platform} in {region} after a separate interface experiment.",
            "unrelated_interface",
            unrelated_metric,
            platform,
            region,
            cohort,
            observed_start,
            observed_end,
            ["different feature and outcome"],
        ),
        (
            "irrelevant",
            "outside_time_window",
            "change",
            f"A maintenance operation touched {feature.replace('_', ' ')} three months before the investigated rollout.",
            feature,
            metric,
            platform,
            region,
            cohort,
            observed_start - timedelta(days=100),
            observed_start - timedelta(days=99),
            ["event does not overlap the investigation window"],
        ),
        (
            "irrelevant",
            "unrelated_incident",
            "change",
            f"A batch reporting delay affected finance exports but did not serve the {feature.replace('_', ' ')} path.",
            "finance_export",
            "finance export freshness",
            platform,
            region,
            cohort,
            observed_start,
            observed_end,
            ["incident belongs to another component"],
        ),
    ]

    rows: list[dict[str, Any]] = []
    for position, spec in enumerate(specs, start=1):
        (
            label,
            rationale_code,
            source_type,
            text,
            evidence_feature,
            evidence_metric,
            evidence_platform,
            evidence_region,
            evidence_cohort,
            start,
            end,
            limitations,
        ) = spec
        text, surface_template_id = _surface_text(
            split,
            rationale_code,
            text,
            feature=feature,
            metric=metric,
            mechanism=mechanism,
            unrelated_metric=unrelated_metric,
            platform=platform,
            region=region,
            cohort=cohort,
            other_platform=other_platform,
            other_region=other_region,
        )
        sample_id = f"{family_id}-P{position:02d}"
        rows.append(
            {
                "sample_id": sample_id,
                "scenario_family_id": family_id,
                "dataset_id": dataset_id,
                "split": split,
                "synthetic": True,
                "difficulty": "hard"
                if rationale_code
                in {
                    "same_scope_alternative_mechanism",
                    "aggregate_without_cohort",
                    "rollback_without_recovery",
                }
                else "standard",
                "surface_template_id": surface_template_id,
                "hypothesis": hypothesis,
                "evidence": _evidence(
                    f"{family_id}-E{position:02d}",
                    source_type=source_type,
                    text=text,
                    feature=evidence_feature,
                    metric=evidence_metric,
                    platform=evidence_platform,
                    region=evidence_region,
                    cohort=evidence_cohort,
                    start=start,
                    end=end,
                    collected_at=collected,
                    limitations=limitations,
                ),
                "label": label,
                "rationale_code": rationale_code,
            }
        )
    return rows


def build() -> dict[str, list[dict[str, Any]]]:
    outputs = {"train": [], "dev": [], "test": [], "integration": []}
    for split, domain_indexes in SPLIT_DOMAINS.items():
        dataset_id = {
            "train": "PP-FT-D",
            "dev": "PP-FT-D",
            "test": "PP-FT-T",
            "integration": "PP-FT-I",
        }[split]
        variant_count = 3 if split == "integration" else 4
        for domain_index in domain_indexes:
            for variant_index in range(variant_count):
                outputs[split].extend(
                    _family_rows(
                        dataset_id=dataset_id,
                        split=split,
                        domain_index=domain_index,
                        variant_index=variant_index,
                    )
                )
    return outputs


def manifest_for(paths: DatasetPaths, outputs: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    files = {split: paths.split(split).name for split in outputs}
    generator_files = {
        "productpulse_ft/dataset_builder.py": sha256_file(Path(__file__)),
        "productpulse_ft/schema.py": sha256_file(Path(__file__).with_name("schema.py")),
    }
    return {
        "schema_version": "1.0",
        "experiment_id": "productpulse-evidence-relation-classifier-v0.1",
        "dataset_status": "frozen",
        "frozen_on": "2026-11-16",
        "synthetic_data": True,
        "pp_h2_assets_read": False,
        "split_unit": "scenario_family_id",
        "label_order": ["support", "contradict", "scope_gap", "irrelevant"],
        "files": files,
        "counts": {
            split: {
                "samples": len(rows),
                "families": len({row["scenario_family_id"] for row in rows}),
                "labels": dict(sorted(Counter(row["label"] for row in rows).items())),
            }
            for split, rows in outputs.items()
        },
        "frozen_test_policy": (
            "PP-FT-T is evaluation-only and must not be used for prompting, tuning, remediation, "
            "threshold selection, or training."
        ),
        "integration_policy": (
            "PP-FT-I is reserved for optional runtime integration tests after classifier promotion."
        ),
        "files_sha256": {files[split]: sha256_file(paths.split(split)) for split in outputs},
        "generator_files_sha256": generator_files,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build isolated synthetic PP-FT datasets.")
    parser.add_argument("--write", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    outputs = build()
    summary = {
        split: {"samples": len(rows), "families": len({r["scenario_family_id"] for r in rows})}
        for split, rows in outputs.items()
    }
    if not args.write:
        print(json.dumps(summary, indent=2))
        raise SystemExit("Dry run only: use --write to create PP-FT assets")
    paths = DatasetPaths(experiment_root())
    for split, rows in outputs.items():
        write_jsonl(paths.split(split), rows)
    manifest = manifest_for(paths, outputs)
    paths.manifest.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest["counts"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
