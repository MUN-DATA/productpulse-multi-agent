"""Fixed three-example development diagnostic. Golden is read only in prepare/score."""

import argparse
import json
import signal
import time
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    digest_json,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

DEST = base.ROOT / "outputs/v2-fewshot-diagnostic-20261120"
EXAMPLES = tuple(f"PP-FT2-D-F01-P{i}" for i in (1, 2, 3))


def messages(row, demos):
    original = base.messages(row)
    result = [original[0]]
    for demo in demos:
        if demo["sample_id"] not in EXAMPLES or demo["sample_id"] == row["sample_id"]:
            raise ValueError("invalid or overlapping demonstration")
        result.extend([demo["user"], {"role": "assistant", "content": demo["answer"]}])
    if tuple(d["sample_id"] for d in demos) != EXAMPLES:
        raise ValueError("demonstration selection/order drift")
    return result + [original[1]]


def runtime_rows():
    return [r for split, r in base.rows() if split == "dev"]


def fingerprints():
    return {
        "code": sha256_file(Path(__file__)),
        "base_code": sha256_file(Path(base.__file__)),
        "runtime": {s: sha256_file(base.DATA / "runtime" / f"{s}.jsonl") for s in ("train", "dev")},
        "model": asset_hashes(base.MODEL),
        "environment": environment(),
    }


def prepare():
    # Train labels are permitted demonstrations; dev truth is not read here or in run().
    path = base.DATA / "golden/train.jsonl"
    labels = {r["sample_id"]: r["label"] for r in map(json.loads, path.read_text().splitlines())}
    train = {r["sample_id"]: r for split, r in base.rows() if split == "train"}
    demos = [
        {
            "sample_id": key,
            "user": base.messages(train[key])[1],
            "answer": json.dumps({"label": labels[key]}),
        }
        for key in EXAMPLES
    ]
    if {labels[k] for k in EXAMPLES} != set(base.LABELS):
        raise ValueError("demonstrations must cover three labels")
    plan = {
        "fingerprints": fingerprints(),
        "demos": demos,
        "training_truth_sha256": sha256_file(path),
        "selection": "first authored training family, all three labels, no example search",
        "max_calls": 12,
        "max_seconds": 600,
        "max_tokens": 64,
        "sampler": "argmax",
        "thinking": False,
        "input_sha256": digest_json([messages(r, demos) for r in runtime_rows()]),
        "hypothesis": "Three demonstrations improve strict schema and label mapping",
        "decision": "Inspect all 12 dev outputs; no test promotion or automatic training",
        "limits": "Examples chosen after zero-shot results; exploratory development only",
    }
    DEST.mkdir(parents=True, exist_ok=False)
    RunRecord._write(DEST / "plan.json", plan)


def run():
    plan = json.loads((DEST / "plan.json").read_text())
    rows = runtime_rows()
    if plan["fingerprints"] != fingerprints() or len(rows) != 12:
        raise ValueError("configuration drift")
    if digest_json([messages(r, plan["demos"]) for r in rows]) != plan["input_sha256"]:
        raise ValueError("input drift")
    journal = RunRecord(DEST / "calls.jsonl", {"plan_sha256": sha256_file(DEST / "plan.json")})
    signal.alarm(plan["max_seconds"])
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(str(base.MODEL))
    for index, row in enumerate(rows, 1):
        if index > plan["max_calls"]:
            raise RuntimeError("call cap reached")
        journal.append({"status": "started", "call": index, "sample_id": row["sample_id"]})
        started = time.monotonic()
        rendered = tokenizer.apply_chat_template(
            messages(row, plan["demos"]),
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        raw = generate(
            model,
            tokenizer,
            prompt=rendered,
            max_tokens=plan["max_tokens"],
            sampler=make_sampler(temp=0),
            verbose=False,
        )
        journal.append(
            {
                "status": "finished",
                "call": index,
                "sample_id": row["sample_id"],
                "split": "dev",
                "raw_output": raw,
                "label": base.parse(raw),
                "latency_ms": (time.monotonic() - started) * 1000,
                "input_tokens": len(tokenizer.encode(rendered)),
                "output_tokens_reencoded": len(tokenizer.encode(raw)),
            }
        )
        print(f"{index}/12 {row['sample_id']} {base.parse(raw)}", flush=True)
    journal.complete()
    signal.alarm(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run"])
    args = parser.parse_args()
    prepare() if args.action == "prepare" else run()
