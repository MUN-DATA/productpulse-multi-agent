"""Authoring asset only: new development families, not independent test data."""
# ruff: noqa: E501

import argparse
import json
from collections import Counter
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    digest_json,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

DEST = base.ROOT / "v2_expanded"
# Three contrast observations per family: supported/refuted/insufficient.
FAMILIES = [
    (
        "train",
        "segment_counterexample",
        "Every target checkout used the new payment widget.",
        [
            "The finalized target-only registry maps every checkout to the new widget. Returning-user records are missing but are outside the target cohort.",
            "A verified target checkout used the legacy widget. Most other target records were lost.",
            "Every returning-user checkout used the new widget. The report does not identify any target-cohort checkout.",
        ],
    ),
    (
        "train",
        "absence_after_watermark",
        "No target export completed in the observation window.",
        [
            "The authoritative completion log covers the entire target window with no omissions; its finalized watermark is later than the window end. It contains no target completion.",
            "One authenticated target completion has an event timestamp within the window. The remainder of the log is missing.",
            "The completion log contains no matching row, but its finalized watermark is before the window starts.",
        ],
    ),
    (
        "train",
        "existential_partial",
        "At least one target user encountered warning W3.",
        [
            "A verified target session records W3. Records for other target users are missing.",
            "The finalized exhaustive target-session ledger contains no W3 warning anywhere in the window.",
            "The dashboard lists W3 warnings, but all session-to-cohort mappings have been removed.",
        ],
    ),
    (
        "train",
        "segment_metric_text",
        "The target mobile cohort missed its completion-rate guardrail.",
        [
            "The trusted metric service marks the mobile target cohort below its guardrail. The all-platform aggregate passes. No rate needs to be recomputed.",
            "The trusted metric service marks the mobile target cohort above its guardrail. The all-platform aggregate fails.",
            "The trusted metric service marks the all-platform aggregate below its guardrail; it provides no mobile-cohort result.",
        ],
    ),
    (
        "train",
        "latest_authoritative_state",
        "The target toggle was enabled at the end of the observation window.",
        [
            "The authoritative configuration history ends the window in enabled state. An earlier cache still says disabled.",
            "The authoritative configuration history ends the window in disabled state. An earlier cache still says enabled.",
            "Two snapshots disagree on toggle state, and neither includes a timestamp or authority designation.",
        ],
    ),
    (
        "train",
        "negation_interval",
        "The target route never entered maintenance mode during the window.",
        [
            "An uninterrupted authoritative state history shows active mode throughout the full target window; maintenance mode is mutually exclusive with active mode.",
            "A verified target state transition entered maintenance mode within the window. Records outside that instant are missing.",
            "The route is active in snapshots taken at both endpoints, but no record of intervening transitions exists.",
        ],
    ),
    (
        "train",
        "retry_identity",
        "The first attempt of target request k7 succeeded.",
        [
            "The attempt ledger explicitly marks k7 attempt 1 successful; attempt 2 is absent because no retry was required.",
            "The attempt ledger marks k7 attempt 1 failed and attempt 2 successful.",
            "The final request summary says k7 eventually succeeded; attempt-level records were discarded.",
        ],
    ),
    (
        "train",
        "corrected_evidence",
        "The target deployment included component C.",
        [
            "A signed final deployment manifest lists component C. A draft manifest omitted C and is explicitly superseded.",
            "A signed final deployment manifest excludes component C. A draft listed C and is explicitly superseded.",
            "Two deployment manifests disagree about C, and their version order and approval status are unavailable.",
        ],
    ),
    (
        "train",
        "partial_order_witness",
        "Target job J finished before its notification was sent.",
        [
            "A single trusted sequencer records J finished, then its notification sent. Wall-clock timestamps are missing.",
            "A single trusted sequencer records J notification sent, then J finished. Wall-clock timestamps are missing.",
            "Separate unsequenced logs contain J finished and J notification sent; no timestamps or cross-log ordering are available.",
        ],
    ),
    (
        "train",
        "error_identity",
        "The target transaction encountered authorization error A4.",
        [
            "The target transaction trace contains A4. Its unrelated rendering trace is missing.",
            "A finalized complete target trace contains no A4. A different transaction contains A4.",
            "An A4 error record exists but its transaction identifier is unreadable.",
        ],
    ),
    (
        "train",
        "window_event_vs_ingest",
        "Target message M was sent during the observation window.",
        [
            "M has a verified send event_time within the target window; ingestion occurred after the window ended.",
            "M has a verified send event_time before the target window; ingestion occurred inside the window.",
            "M was ingested during the target window, but its send event_time is unavailable.",
        ],
    ),
    (
        "train",
        "universal_exposure",
        "Every target session was exposed to flag F.",
        [
            "The finalized target session registry is exhaustively joined to flag assignments; all target sessions are assigned F.",
            "One verified target session was not assigned F; assignments for remaining target sessions are missing.",
            "All sessions in a non-exhaustive target sample were assigned F; sampling coverage is not known.",
        ],
    ),
    (
        "dev",
        "subset_containment",
        "All target tablet sessions passed the accessibility check.",
        [
            "A finalized exhaustive report says every session in the rollout passed. The target tablet sessions are explicitly a subset of that rollout.",
            "One verified target tablet session failed the accessibility check. The rest of the rollout report is missing.",
            "One session in the rollout failed, but its device type is unknown. Target tablets are only a subset of the rollout.",
        ],
    ),
    (
        "dev",
        "absence_retention_hole",
        "No target refund was issued in the window.",
        [
            "The immutable refund ledger is exhaustive for the target window and finalized; it lists no target refund. A separate debug log was deleted.",
            "An authenticated target refund receipt has an issue time within the window. The ledger has a retention hole elsewhere.",
            "The refund query returns no target row, but the ledger purged the middle of the target window.",
        ],
    ),
    (
        "dev",
        "logical_implication",
        "Target session S displayed the consent dialog.",
        [
            "The verified S trace records a consent-dialog acceptance. The documented invariant says an acceptance can only be recorded after that same session displayed the dialog.",
            "The complete S execution trace ends before entering the UI; it confirms no dialog could be displayed.",
            "The S trace records an optional consent preference loaded from storage. Preferences may be loaded without displaying any dialog.",
        ],
    ),
    (
        "dev",
        "population_redefinition",
        "The target new-account cohort passed the activation guardrail.",
        [
            "The metric service reports a passing result for new accounts using exactly the task cohort definition. The all-account result fails.",
            "The metric service reports a failing result for new accounts using exactly the task cohort definition. The all-account result passes.",
            "The metric service reports a passing result for a cohort called new accounts, but it uses first-device-install instead of the task's account-creation definition.",
        ],
    ),
    (
        "dev",
        "snapshot_vs_version",
        "The target client's effective policy at request time was policy V2.",
        [
            "A signed request-time attestation names V2 as the policy actually loaded by the target client. The server had already published V3.",
            "A signed request-time attestation names V1 as the policy actually loaded by the target client. The server dashboard displays V2.",
            "The server published V2 before the target request, but there is no record of when the client fetched or activated it.",
        ],
    ),
    (
        "dev",
        "uncertainty_bounds",
        "The target upload finished before the deadline.",
        [
            "The trusted clock-correction service places the upload completion interval entirely before the deadline. The precise completion instant is unknown.",
            "The trusted clock-correction service places the upload completion interval entirely after the deadline. The precise completion instant is unknown.",
            "The trusted clock-correction service places the upload completion interval across the deadline, with possible completion times on either side.",
        ],
    ),
]


def build():
    runtime, golden = {"train": [], "dev": []}, {"train": [], "dev": []}
    for index, (split, family, claim, evidence) in enumerate(FAMILIES, 1):
        for variant, (label, text) in enumerate(zip(base.LABELS, evidence, strict=True), 1):
            key = f"PP-FT2-E-F{index:02d}-P{variant}"
            scope = {"platform": "all", "region": "all", "cohort": "task_defined_target"}
            window = {"start": "2026-02-01T10:00:00Z", "end": "2026-02-01T11:00:00Z"}
            row = {
                "sample_id": key,
                "synthetic": True,
                "claim": {
                    "text": claim,
                    "feature": family,
                    "scope": dict(scope),
                    "window": dict(window),
                },
                "evidence": {"text": text, "scope": dict(scope), "window": dict(window)},
            }
            base.messages(row)
            runtime[split].append(row)
            golden[split].append(
                {
                    "sample_id": key,
                    "label": label,
                    "family": family,
                    "review": "Codex-authored nonblind draft; no independent human review",
                }
            )
    return runtime, golden


def prepare():
    runtime, golden = build()
    fingerprints = [digest_json(base.messages(r)[1]) for rows in runtime.values() for r in rows]
    old = {digest_json(base.messages(r)[1]) for _, r in base.rows()}
    if len(set(fingerprints)) != 54 or old & set(fingerprints):
        raise ValueError("duplicate payload")
    DEST.mkdir(exist_ok=False)
    for name, data in (("runtime", runtime), ("golden", golden)):
        (DEST / name).mkdir()
        for split, rows in data.items():
            with (DEST / name / f"{split}.jsonl").open("x") as handle:
                handle.write("".join(json.dumps(r) + "\n" for r in rows))
    packet = [
        {
            "sample_id": r["sample_id"],
            "payload": json.loads(base.messages(r)[1]["content"]),
            "reviewer_label": None,
            "rationale": None,
        }
        for rows in runtime.values()
        for r in rows
    ]
    RunRecord._write(DEST / "review_packet.json", packet)
    RunRecord._write(
        DEST / "manifest.json",
        {
            "counts": {s: dict(Counter(g["label"] for g in rows)) for s, rows in golden.items()},
            "new_families": 18,
            "new_pairs": 54,
            "train_pairs": 36,
            "dev_pairs": 18,
            "status": "development assets, not independent holdout",
            "code": sha256_file(Path(__file__)),
            "files": {str(p.relative_to(DEST)): sha256_file(p) for p in DEST.rglob("*.json*")},
        },
    )


if __name__ == "__main__":
    argparse.ArgumentParser().parse_args()
    prepare()
