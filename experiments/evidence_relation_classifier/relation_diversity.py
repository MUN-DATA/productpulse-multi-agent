"""Training-only relation rewrites with explicit ancestry; no new independent families."""
# ruff: noqa: E501

import copy
import re
from collections import Counter

from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    experiment_root,
    load_jsonl,
)

MECHANISM_PAIRS = (
    ("The request entered {m}; the error was returned by that step, not by an earlier dependency.",
     "The request did not enter {m}; an earlier dependency returned the error and ended the request."),
    ("The last recorded operation is {m}, whose invocation completed with an error.",
     "The last recorded operation is an upstream dependency; the invocation count for {m} is zero."),
    ("Upstream processing completed successfully. Processing of {m} then failed for the same sessions.",
     "Upstream processing failed. Processing of {m} was consequently skipped for the same sessions."),
    ("Error reports identify execution inside {m}; they rule out an error before entry into that step.",
     "Error reports identify execution before {m}; they rule out entry into that step."),
    ("The failing operation belongs to {m}. Earlier operations returned successfully.",
     "The failing operation precedes {m}. No operation belonging to {m} was executed."),
    ("A request reaches {m} only after the upstream check succeeds; the recorded failure is in {m}.",
     "A request reaches {m} only after the upstream check succeeds; that check failed and blocked entry."),
    ("These sessions passed the preceding service and encountered the error while executing {m}.",
     "These sessions encountered the error in the preceding service and never began executing {m}."),
    ("The upstream stage has success records, followed by an error record attributed to {m}.",
     "The upstream stage has an error record, with no subsequent execution record for {m}."),
)

ROLLBACK_PAIRS = (
    ("With the {f} setting removed from the target population, {metric} recovered across both subsequent intervals.",
     "With the {f} setting removed from the target population, {metric} remained depressed across both subsequent intervals."),
    ("Disabling {f} was followed by disappearance of the {metric} deficit in the monitored target segment.",
     "Disabling {f} was followed by persistence of the {metric} deficit in the monitored target segment."),
    ("The same target cohort lost exposure to {f}; its {metric} deficit then disappeared rather than persisted.",
     "The same target cohort lost exposure to {f}; its {metric} deficit persisted rather than disappeared."),
    ("After the target setting was reverted, both follow-up readings of {metric} returned to the earlier range.",
     "After the target setting was reverted, both follow-up readings of {metric} stayed below the earlier range."),
)


def build():
    root = experiment_root()
    original = load_jsonl(root / "data/train.jsonl") + load_jsonl(root / "data_v2/hard_train.jsonl")
    changed, ancestry = [], []
    families = sorted({r["scenario_family_id"] for r in original})
    family_index = {f: i for i, f in enumerate(families)}
    for row in original:
        new = copy.deepcopy(row)
        code = row["rationale_code"]
        index = family_index[row["scenario_family_id"]]
        mechanism = re.search(r"introduced a (.*?) issue and", row["hypothesis"]["text"])[1]
        pair_type = None
        if code in {"mechanism_report_in_scope", "exact_mechanism",
                    "same_scope_alternative_mechanism", "alternative_upstream_exact_scope"}:
            pair_type = f"execution-order-{index % len(MECHANISM_PAIRS)}"
            text = MECHANISM_PAIRS[index % len(MECHANISM_PAIRS)][row["label"] == "contradict"]
            new["evidence"]["text"] = "For the investigated population during the observation window: " + text.format(m=mechanism)
        elif code in {"rollback_recovery_in_scope", "rollback_recovery", "rollback_without_recovery"}:
            pair_type = f"rollback-outcome-{index % len(ROLLBACK_PAIRS)}"
            text = ROLLBACK_PAIRS[index % len(ROLLBACK_PAIRS)][row["label"] == "contradict"]
            new["evidence"]["text"] = text.format(
                f=row["hypothesis"]["feature"].replace("_", " "), metric=row["hypothesis"]["metric"])
        if pair_type:
            new["sample_id"] = "PP-FT-RW-" + row["sample_id"]
            new["evidence"]["evidence_id"] = new["sample_id"] + "-E1"
            new["surface_template_id"] = pair_type + ":" + row["label"]
            ancestry.append({"sample_id": new["sample_id"], "parent_sample_id": row["sample_id"],
                             "parent_family": row["scenario_family_id"], "template": pair_type,
                             "label": row["label"],
                             "kind": "synthetic replacement observation preserving relation label; "
                                     "not strictly fact-identical paraphrase"})
        changed.append(new)
    assert Counter(r["label"] for r in changed) == Counter(r["label"] for r in original)
    return original, changed, ancestry
