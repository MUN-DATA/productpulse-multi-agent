"""V2 authoring/seed validator only. Runtime payload and evaluator truth are separate."""
# ruff: noqa: E501 -- keep individually authored evidence sentences readable

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "v2_atomic"
LABELS = ("supported", "refuted", "insufficient")

# Each explicitly authored family contains positive, negative and incomplete observations.
# This file is an authoring asset, never an inference data source.
FAMILIES = [
    (
        "train",
        "execution_receipt",
        "voucher_apply",
        "ios",
        "sg",
        "Request r17 executed the voucher validation step.",
        [
            "The complete trace for r17 contains a voucher-validation entry span and exit span.",
            "The complete trace for r17 ends at authentication rejection; the trace confirms no later step executed.",
            "The r17 trace begins after validation logging stopped; the earlier spans are unavailable.",
        ],
        ["direct_execution_record", "complete_trace_excludes_execution", "incomplete_trace"],
    ),
    (
        "train",
        "bounded_counter",
        "receipt_upload",
        "android",
        "au",
        "At least 20 target uploads failed during the observation interval.",
        [
            "The exhaustive target upload ledger has 24 failures and 76 successes in the interval.",
            "The exhaustive target upload ledger has 7 failures and 93 successes in the interval.",
            "A sampled upload ledger contains 7 target failures; the sampling fraction is unknown.",
        ],
        ["threshold_met", "exhaustive_below_threshold", "sample_not_population"],
    ),
    (
        "train",
        "complete_configuration",
        "saved_search",
        "web",
        "sg",
        "The saved-search switch was disabled throughout the observation interval.",
        [
            "A complete switch audit reports disabled at interval start and no state transitions before interval end.",
            "A complete switch audit records enabled at interval start and disabled halfway through the interval.",
            "A switch snapshot at interval end reports disabled; no earlier audit entries are retained.",
        ],
        ["full_interval_disabled", "part_interval_enabled", "snapshot_not_interval"],
    ),
    (
        "train",
        "fixed_metric_interval",
        "quick_reply",
        "ios",
        "au",
        "The target send-success rate was below 90 percent during the interval.",
        [
            "The finalized target ledger records 80 successful sends out of all 100 attempts in the interval.",
            "The finalized target ledger records 95 successful sends out of all 100 attempts in the interval.",
            "There were 80 successful target sends, but the attempt count was not collected.",
        ],
        ["ratio_below_threshold", "ratio_above_threshold", "missing_denominator"],
    ),
    (
        "train",
        "individual_order",
        "seat_select",
        "android",
        "sg",
        "For request q8, inventory reservation finished before payment authorization began.",
        [
            "The q8 sequence ledger lists reservation-finished at position 4 and authorization-started at position 5.",
            "The q8 sequence ledger lists authorization-started at position 4 and reservation-finished at position 5.",
            "The q8 ledger includes both events, but their sequence positions and timestamps were dropped.",
        ],
        ["ordered_before", "ordered_after", "order_unobserved"],
    ),
    (
        "train",
        "recovery_threshold",
        "address_verify",
        "web",
        "au",
        "After rollback, the target completion rate reached at least 95 percent in both follow-up intervals.",
        [
            "The finalized target rates in the two follow-up intervals are 96 percent and 97 percent.",
            "The finalized target rates in the two follow-up intervals are 96 percent and 89 percent.",
            "The first target follow-up interval is finalized at 96 percent; the second has no data yet.",
        ],
        ["both_intervals_pass", "one_interval_fails", "followup_incomplete"],
    ),
    (
        "train",
        "scoped_reproduction",
        "audio_preview",
        "ios",
        "sg",
        "The target audio-preview test session reproduced error E9.",
        [
            "The complete record for the target iOS test session includes error E9 at the preview step.",
            "The complete record for the target iOS test session reports preview success and no errors.",
            "An Android test session reports preview success and no errors; the iOS test record is absent.",
        ],
        ["error_observed", "complete_success_record", "different_platform"],
    ),
    (
        "train",
        "measurement_coverage",
        "profile_banner",
        "android",
        "au",
        "All 100 target sessions have a recorded banner-impression event.",
        [
            "A complete join of the target session registry and impression ledger finds one or more events for each of the 100 IDs.",
            "A complete join finds events for 91 of the 100 target IDs; the ledger is finalized for this interval.",
            "There are 100 impression events, but repeated session IDs were not deduplicated.",
        ],
        [
            "complete_per_id_coverage",
            "missing_ids_in_complete_ledger",
            "events_not_unique_sessions",
        ],
    ),
    (
        "dev",
        "mutually_exclusive_branch",
        "parcel_redirect",
        "web",
        "nz",
        "Request z4 entered the manual-review branch.",
        [
            "The workflow records exactly one branch per request. For z4, the chosen branch is manual-review.",
            "The workflow records exactly one branch per request. For z4, the chosen branch is auto-accept.",
            "A manual-review record exists, but its request identifier is unavailable.",
        ],
        ["selected_branch", "exclusive_other_branch", "missing_identity"],
    ),
    (
        "dev",
        "clock_uncertainty",
        "file_share",
        "mobile_web",
        "nz",
        "For transfer t2, approval occurred before download began.",
        [
            "Using synchronized clocks, t2 approval is at 10:01:00 and its download begins at 10:01:05.",
            "Using synchronized clocks, t2 approval is at 10:01:05 and its download begins at 10:01:00.",
            "Different clocks record t2 approval at 10:01:00 and download at 10:01:05; their unknown clock offset can exceed 30 seconds.",
        ],
        ["synchronized_before", "synchronized_after", "clock_offset_unknown"],
    ),
    (
        "dev",
        "weighted_segment_reconstruction",
        "language_pack",
        "web",
        "nz",
        "The target new-user success rate is below 80 percent.",
        [
            "Finalized counts: 100 target new-user attempts with 70 successes, and 900 returning-user attempts with 900 successes.",
            "Finalized counts: 100 target new-user attempts with 90 successes, and 900 returning-user attempts with 540 successes.",
            "The finalized combined success rate is 85 percent; new and returning users are not separated.",
        ],
        ["target_segment_below", "target_segment_above", "aggregate_without_segment"],
    ),
    (
        "dev",
        "collection_delay_bound",
        "trip_receipt",
        "mobile_web",
        "nz",
        "Request u6 produced no receipt event during the observation interval.",
        [
            "The receipt collector is lossless and has a maximum delay of 10 minutes. A complete query 30 minutes after interval end finds no u6 event.",
            "A validated receipt event for u6 has event_time inside the observation interval, despite collection occurring after interval end.",
            "A query one minute after interval end finds no u6 event. Receipt collection may lag by up to 10 minutes.",
        ],
        ["absence_with_complete_collection", "event_time_present", "collection_not_complete"],
    ),
]


def payload(row):
    """Strict runtime allowlist, never expose family, split, reason or truth."""
    if set(row) != {"sample_id", "synthetic", "claim", "evidence"}:
        raise ValueError("runtime row contains unexpected fields")
    if row["synthetic"] is not True:
        raise ValueError("synthetic marker required")
    for key in ("claim", "evidence"):
        expected = {"text", "scope", "window"} | ({"feature"} if key == "claim" else set())
        value = row[key]
        if set(value) != expected:
            raise ValueError("unexpected nested fields")
        if set(value["scope"]) != {"platform", "region", "cohort"}:
            raise ValueError("unexpected scope fields")
        if set(value["window"]) != {"start", "end"}:
            raise ValueError("unexpected window fields")
        scalars = [value["text"], *value["scope"].values(), *value["window"].values()]
        if key == "claim":
            scalars.append(value["feature"])
        if not all(isinstance(v, str) and v.strip() for v in scalars):
            raise ValueError("runtime fields must be nonempty strings")
    return {"claim": row["claim"], "evidence": row["evidence"]}


def build():
    runtime = {"train": [], "dev": []}
    truth = {"train": [], "dev": []}
    for index, (split, structure, feature, platform, region, claim, texts, reasons) in enumerate(
        FAMILIES, start=1
    ):
        family = f"PP-FT2-D-F{index:02d}"
        # Fixed synthetic windows and explicit scope, shared by every label.
        scope = {"platform": platform, "region": region, "cohort": "new_users"}
        window = {"start": "2026-01-01T10:00:00Z", "end": "2026-01-01T11:00:00Z"}
        for variant, (label, text, reason) in enumerate(zip(LABELS, texts, reasons, strict=True)):
            sample_id = f"{family}-P{variant + 1}"
            row = {
                "sample_id": sample_id,
                "synthetic": True,
                "claim": {
                    "text": claim,
                    "feature": feature,
                    "scope": dict(scope),
                    "window": dict(window),
                },
                "evidence": {"text": text, "scope": dict(scope), "window": dict(window)},
            }
            # Cross-platform observation must also have correct structured metadata.
            if reason == "different_platform":
                row["evidence"]["scope"]["platform"] = "android"
            if structure == "recovery_threshold":
                row["claim"]["text"] += (
                    " Rollback precedes the observation window; the two follow-up intervals"
                    " partition that window. This claim does not assert a causal effect."
                )
            runtime[split].append(row)
            truth[split].append(
                {
                    "sample_id": sample_id,
                    "label": label,
                    "family": family,
                    "semantic_structure": structure,
                    "reason_code": reason,
                    "review_status": "pending_human_review",
                    "author": "Codex synthetic draft",
                    "pair_role": "contrast_group_not_independent_sample",
                }
            )
    return runtime, truth


def audit(runtime, truth):
    ids = []
    structures = {}
    fingerprints = {}
    families = {}
    for split in ("train", "dev"):
        rows, golden = runtime[split], truth[split]
        if [r["sample_id"] for r in rows] != [r["sample_id"] for r in golden]:
            raise ValueError("runtime/truth mismatch")
        ids.extend(r["sample_id"] for r in rows)
        structures[split] = {g["semantic_structure"] for g in golden}
        families[split] = {g["family"] for g in golden}
        fingerprints[split] = set()
        for row in rows:
            clean = payload(row)
            fingerprint = json.dumps(clean, sort_keys=True).lower()
            if fingerprint in fingerprints[split]:
                raise ValueError("duplicate payload")
            fingerprints[split].add(fingerprint)
        expected = 8 if split == "train" else 4
        if Counter(g["label"] for g in golden) != dict.fromkeys(LABELS, expected):
            raise ValueError("label distribution drift")
    if len(ids) != len(set(ids)) or structures["train"] & structures["dev"]:
        raise ValueError("duplicate ID or overlapping semantic structure")
    if fingerprints["train"] & fingerprints["dev"]:
        raise ValueError("cross-split duplicate payload")
    if families["train"] & families["dev"]:
        raise ValueError("cross-split family overlap")
    # Lexical screening is a review aid, not a semantic independence certificate.
    similarities = []
    for train in runtime["train"]:
        for dev in runtime["dev"]:
            a, b = [
                set(
                    re.findall(
                        r"[a-z]+", r["claim"]["text"].lower() + " " + r["evidence"]["text"].lower()
                    )
                )
                for r in (train, dev)
            ]
            similarities.append((len(a & b) / len(a | b), train["sample_id"], dev["sample_id"]))
    return {
        "pairs": len(ids),
        "train_pairs": len(runtime["train"]),
        "dev_pairs": len(runtime["dev"]),
        "families": 12,
        "semantic_structures_overlap": False,
        "exact_payload_duplicates": 0,
        "cross_split_lexical_top5": sorted(similarities, reverse=True)[:5],
        "semantic_near_duplicate_review": "pending manual review; lexical score is insufficient",
        "label_review": "pending; automated checks cannot verify semantic truth",
        "limitations": "Structures are author-assigned; shared broad reasoning skills remain. "
        "No claim of independent blind evaluation or production coverage.",
    }


def write():
    if ROOT.exists():
        raise ValueError("draft already exists; do not overwrite reviewed assets")
    runtime, truth = build()
    result = audit(runtime, truth)
    ROOT.mkdir()
    for name, data in (("runtime", runtime), ("golden", truth)):
        (ROOT / name).mkdir()
        for split, rows in data.items():
            (ROOT / name / f"{split}.jsonl").write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
            )
    # Packet with empty answers, plus a separate key; not a claim of completed blind review.
    packet = [
        {
            "sample_id": row["sample_id"],
            **payload(row),
            "reviewer_label": None,
            "reviewer_rationale": None,
            "ambiguity": None,
        }
        for split in ("train", "dev")
        for row in runtime[split]
    ]
    random.Random(20261120).shuffle(packet)
    (ROOT / "review_packet.json").write_text(json.dumps(packet, indent=2))
    result["files_sha256"] = {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(ROOT.rglob("*.json*"))
    }
    result["builder_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (ROOT / "manifest.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write:
        write()
    else:
        print(json.dumps(audit(*build()), indent=2))
