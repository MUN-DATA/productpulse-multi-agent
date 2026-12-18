"""Development-only relation counterfactuals; never an independent holdout."""
# ruff: noqa: E501

import argparse
import json
import random
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from experiments.evidence_relation_classifier import v3_semantic as core

DEST = core.base.ROOT / "v3_relation_development"
# Each family: split, name, fixed claim, three labelled sentence lists.
# Reordering changes discourse order only; fact/relationship changes live in the triples.
FAMILIES = [
    (
        "train",
        "routing_priority",
        "The effective destination for parcel P is the locker.",
        [
            (
                "supported",
                [
                    "The dispatch instruction overrides the booking preference.",
                    "The dispatch instruction selects the locker.",
                    "The booking preference selects the doorstep.",
                ],
            ),
            (
                "refuted",
                [
                    "The booking preference overrides the dispatch instruction.",
                    "The dispatch instruction selects the locker.",
                    "The booking preference selects the doorstep.",
                ],
            ),
            (
                "insufficient",
                [
                    "Which source overrides the other is not specified.",
                    "The dispatch instruction selects the locker.",
                    "The booking preference selects the doorstep.",
                ],
            ),
        ],
    ),
    (
        "train",
        "certificate_supersession",
        "The valid inspection result for machine M is cleared.",
        [
            (
                "supported",
                [
                    "Certificate Birch supersedes certificate Alder for machine M.",
                    "Birch records cleared.",
                    "Alder records quarantined.",
                    "Cleared and quarantined are mutually exclusive inspection results.",
                ],
            ),
            (
                "refuted",
                [
                    "Certificate Alder supersedes certificate Birch for machine M.",
                    "Birch records cleared.",
                    "Alder records quarantined.",
                    "Cleared and quarantined are mutually exclusive inspection results.",
                ],
            ),
            (
                "insufficient",
                [
                    "Neither certificate has established precedence or a known validity date for machine M.",
                    "Birch records cleared.",
                    "Alder records quarantined.",
                    "Cleared and quarantined are mutually exclusive inspection results.",
                ],
            ),
        ],
    ),
    (
        "train",
        "exclusive_membership",
        "Shipment S is in the express class.",
        [
            (
                "supported",
                [
                    "The verified classification record places shipment S in express.",
                    "Express excludes economy and economy excludes express.",
                ],
            ),
            (
                "refuted",
                [
                    "The verified classification record places shipment S in economy.",
                    "Express excludes economy and economy excludes express.",
                ],
            ),
            (
                "insufficient",
                [
                    "The classification record for shipment S is unavailable.",
                    "Express excludes economy and economy excludes express.",
                ],
            ),
        ],
    ),
    (
        "train",
        "durable_effect",
        "Migration B changed the stored billing category.",
        [
            (
                "supported",
                [
                    "The verified execution record says migration B committed its billing-category update.",
                    "A preview of that update also exists but has no write authority.",
                ],
            ),
            (
                "refuted",
                [
                    "The verified execution record says migration B only previewed its billing-category update and made no write.",
                    "A preview of that update also exists but has no write authority.",
                ],
            ),
            (
                "insufficient",
                [
                    "The verified execution record for migration B is unavailable, so whether its update committed is unknown.",
                    "A preview of that update also exists but has no write authority.",
                ],
            ),
        ],
    ),
    (
        "dev",
        "exception_applicability",
        "Reservation R qualifies for a fee waiver.",
        [
            (
                "supported",
                [
                    "The signed decision denies a waiver under the standard rule but grants it under the exception rule.",
                    "For R the exception rule applies and the standard rule does not apply.",
                ],
            ),
            (
                "refuted",
                [
                    "The signed decision denies a waiver under the standard rule but grants it under the exception rule.",
                    "For R the standard rule applies and the exception rule does not apply.",
                ],
            ),
            (
                "insufficient",
                [
                    "The signed decision denies a waiver under the standard rule but grants it under the exception rule.",
                    "Which rule applies to R is unresolved.",
                ],
            ),
        ],
    ),
    (
        "dev",
        "source_authentication",
        "The current publication state of article Q is public.",
        [
            (
                "supported",
                [
                    "Response Cedar reports Q as public; response Maple reports Q as private.",
                    "Cedar is authenticated as the authoritative current response; Maple is an unauthenticated imitation.",
                    "Public and private are mutually exclusive publication states.",
                ],
            ),
            (
                "refuted",
                [
                    "Response Cedar reports Q as public; response Maple reports Q as private.",
                    "Maple is authenticated as the authoritative current response; Cedar is an unauthenticated imitation.",
                    "Public and private are mutually exclusive publication states.",
                ],
            ),
            (
                "insufficient",
                [
                    "Response Cedar reports Q as public; response Maple reports Q as private.",
                    "Authentication failed to determine which response is authoritative and current.",
                    "Public and private are mutually exclusive publication states.",
                ],
            ),
        ],
    ),
]


def records():
    runtime, golden = {"train": [], "dev": []}, {"train": [], "dev": []}
    scope = {"platform": "web", "region": "synthetic", "cohort": "target"}
    window = {"start": "2026-03-01T10:00:00Z", "end": "2026-03-01T11:00:00Z"}
    rng = random.Random(20261124)
    for family, (split, name, claim, variants) in enumerate(FAMILIES, 1):
        candidates = [
            (label, order, sentences if order == "forward" else sentences[::-1])
            for label, sentences in variants
            for order in ("forward", "reverse")
        ]
        rng.shuffle(candidates)
        for index, (label, order, sentences) in enumerate(candidates, 1):
            sid = f"PP-FT3-R-F{family:02d}-P{index}"
            row = {
                "sample_id": sid,
                "synthetic": True,
                "claim": {
                    "text": claim,
                    "feature": "observable_claim",
                    "scope": scope,
                    "window": window,
                },
                "evidence": {"text": " ".join(sentences), "scope": scope, "window": window},
            }
            core.messages(row)
            runtime[split].append(row)
            golden[split].append(
                {
                    "sample_id": sid,
                    "label": label,
                    "family": name,
                    "order": order,
                    "pair_key": f"F{family:02d}-{label}",
                    "review": "Codex-authored nonblind development data",
                }
            )
    return runtime, golden


def normalized(row):
    return " ".join(
        re.findall(r"[a-z0-9]+", (row["claim"]["text"] + " " + row["evidence"]["text"]).lower())
    )


def prepare():
    runtime, golden = records()
    old = [r for _, r in core.assets.runtime_rows()]
    # Read-only comparison with known post-test diagnostic assets, never incorporate their labels.
    heldout = core.base.ROOT / "v3_holdout/runtime.jsonl"
    old += [json.loads(s) for s in heldout.read_text().splitlines()]
    from experiments.evidence_relation_classifier.v3_sensitivity import probes

    old += [p["row"] for p in probes()]
    old_text = [normalized(r) for r in old]
    rows = runtime["train"] + runtime["dev"]
    if len({r["sample_id"] for r in rows}) != 36:
        raise ValueError("duplicate identity")
    nearest = []
    for r in rows:
        text = normalized(r)
        if text in old_text or r["sample_id"] in {o["sample_id"] for o in old}:
            raise ValueError("copied prior case")
        score, i = max((SequenceMatcher(None, text, t).ratio(), i) for i, t in enumerate(old_text))
        nearest.append(
            {"sample_id": r["sample_id"], "nearest": old[i]["sample_id"], "text_similarity": score}
        )
    DEST.mkdir(exist_ok=False)
    paths = [Path(__file__)]
    for kind, splits in (("runtime", runtime), ("golden", golden)):
        (DEST / kind).mkdir()
        for split, values in splits.items():
            path = DEST / kind / f"{split}.jsonl"
            with path.open("x") as f:
                f.write("".join(json.dumps(v) + "\n" for v in values))
            paths.append(path)
    # Pin the old semantic training examples for later rehearsal; do not export training yet.
    old_replay = [
        r["row"]["sample_id"]
        for r in core.runtime()
        if r["split"] == "train" and r["routing"]["route"] == "semantic"
    ]
    core.RunRecord._write(
        DEST / "manifest.json",
        {
            "hashes": {str(p): core.sha256_file(p) for p in paths},
            "counts": {s: dict(Counter(r["label"] for r in golden[s])) for s in golden},
            "new_pairs": 36,
            "underlying_labelled_scenarios": 18,
            "families": 6,
            "train_families": 4,
            "dev_families": 2,
            "replay_training_ids": old_replay,
            "replay_source_hash": core.sha256_file(core.ROOT / "data/train.jsonl"),
            "near_duplicates": nearest,
            "semantic_independence": False,
            "scope": "Targeted development augmentation informed by known errors, not independent test",
            "training_started": False,
            "prediction_calls": 0,
            "next_gate": "Audit labels and run fixed-weight paired baseline before any training",
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare",))
    parser.parse_args()
    prepare()
