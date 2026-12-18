"""Fixed-weight development comparison; generation reads runtime data only."""

import argparse
import json
from pathlib import Path

from experiments.evidence_relation_classifier import v3_relation_data as data
from experiments.evidence_relation_classifier import v3_sensitivity as engine

core = engine.core
DEST = core.base.ROOT / "outputs/v3-relation-baseline-20261123"
original_config = engine.config


def probes():
    result = []
    for split in ("train", "dev"):
        for line in (data.DEST / "runtime" / f"{split}.jsonl").read_text().splitlines():
            row = json.loads(line)
            core.messages(row)
            result.append({"family": split, "variant": row["sample_id"], "row": row})
    if len(result) != 36 or len({p["variant"] for p in result}) != 36:
        raise ValueError("invalid runtime identities")
    return result


def config():
    manifest = json.loads((data.DEST / "manifest.json").read_text())
    for path, digest in manifest["hashes"].items():
        if core.sha256_file(Path(path)) != digest:
            raise ValueError("dataset drift")
    return {
        **original_config(),
        "wrapper": core.sha256_file(Path(__file__)),
        "manifest": core.sha256_file(data.DEST / "manifest.json"),
        "calls": 72,
        "scope": "36 targeted development inputs, 18 scenarios, six families; not heldout",
    }


def metrics(truth, predictions):
    by_id = {p["sample_id"]: p for p in predictions}
    result = core.classify(truth, predictions)
    pairs = {}
    families = {}
    for row in truth:
        pairs.setdefault(row["pair_key"], []).append(row)
        families.setdefault(row["family"], []).append(row)
    consistent = both_correct = 0
    for rows in pairs.values():
        if len(rows) != 2:
            raise ValueError("incomplete sentence-order pair")
        labels = [by_id[r["sample_id"]]["label"] for r in rows]
        consistent += labels[0] == labels[1] and labels[0] in core.base.LABELS
        both_correct += all(by_id[r["sample_id"]]["label"] == r["label"] for r in rows)
    flips = []
    for family, rows in families.items():
        for order in ("forward", "reverse"):
            pair = [r for r in rows if r["order"] == order and r["label"] != "insufficient"]
            if len(pair) != 2:
                raise ValueError("missing positive/negative control")
            flips.append(
                {
                    "family": family,
                    "order": order,
                    "both_correct": all(by_id[r["sample_id"]]["label"] == r["label"] for r in pair),
                }
            )
    result.update(
        {
            "sentence_order_pairs": len(pairs),
            "order_consistent": consistent,
            "order_both_correct": both_correct,
            "relation_pairs": len(flips),
            "relation_both_correct": sum(x["both_correct"] for x in flips),
            "relation_details": flips,
        }
    )
    return result


def score():
    if json.loads((DEST / "plan.json").read_text()) != config():
        raise ValueError("frozen configuration drift")
    path = DEST / "calls.jsonl"
    marker = json.loads((DEST / "calls.jsonl.run/completed.json").read_text())
    if marker != {"predictions": 144, "output_sha256": core.sha256_file(path)}:
        raise ValueError("incomplete journal")
    rows = [json.loads(s) for s in path.read_text().splitlines()]
    starts = [(r["arm"], r["variant"]) for r in rows if r["status"] == "started"]
    done = [r for r in rows if r["status"] == "finished"]
    if len(set(starts)) != 72 or starts != [(r["arm"], r["variant"]) for r in done]:
        raise ValueError("duplicate or mismatched calls")
    truth = {
        s: [
            json.loads(line)
            for line in (data.DEST / "golden" / f"{s}.jsonl").read_text().splitlines()
        ]
        for s in ("train", "dev")
    }
    reports = {}
    for arm in ("base_zero", "lora_zero"):
        reports[arm] = {}
        for split in truth:
            pred = [
                {"sample_id": r["variant"], "label": r["label"]}
                for r in done
                if r["arm"] == arm and r["family"] == split
            ]
            reports[arm][split] = metrics(truth[split], pred)
    core.RunRecord._write(
        DEST / "report.json",
        {
            "arms": reports,
            "generation_calls": 72,
            "training_runs": 0,
            "paid_api_calls": 0,
            "next_action": "Inspect paired errors before proposing a bounded training intervention",
            "limitations": "Known failure-informed development data, not independent evaluation",
        },
    )


def activate():
    engine.DEST = DEST
    engine.probes = probes
    engine.config = config


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run", "score"))
    args = parser.parse_args()
    activate()
    if args.action == "run":
        engine.run()
        score()
    else:
        {"prepare": engine.prepare, "score": score}[args.action]()
