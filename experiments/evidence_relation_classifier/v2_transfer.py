"""Frozen three-arm development transfer probe; no training or test access."""

import argparse
import gc
import json
import signal
import time
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier import v2_fewshot as few
from experiments.evidence_relation_classifier import v2_steps as steps
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    digest_json,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

DATA = base.ROOT / "v2_expanded"
DEST = base.ROOT / "outputs/v2-transfer-20261121"
ARMS = ("zero", "few", "lora")


def rows():
    result = [json.loads(line) for line in (DATA / "runtime/dev.jsonl").read_text().splitlines()]
    if len(result) != 18 or len({r["sample_id"] for r in result}) != 18:
        raise ValueError("unexpected probe size")
    return result


def messages(row, arm, demos):
    if arm not in ARMS:
        raise ValueError("unknown arm")
    return few.messages(row, demos) if arm == "few" else base.messages(row)


def config():
    demos = json.loads((few.DEST / "plan.json").read_text())["demos"]
    return {
        "model": asset_hashes(base.MODEL),
        "adapter": asset_hashes(steps.DEST / "adapter"),
        "environment": environment(),
        "runtime": sha256_file(DATA / "runtime/dev.jsonl"),
        "demos": demos,
        "inputs": digest_json([[messages(r, arm, demos) for r in rows()] for arm in ARMS]),
        "codes": {
            str(p): sha256_file(p)
            for p in [Path(__file__), Path(base.__file__), Path(few.__file__)]
        },
        "max_calls": 54,
        "max_seconds": 600,
        "max_tokens": 64,
        "sampler": "argmax",
        "thinking": False,
        "selection": "Same frozen 72-step adapter and same three demonstrations",
        "decision": "All failures retained; no automatic training or test promotion",
    }


def prepare():
    plan = config()
    DEST.mkdir(exist_ok=False, parents=True)
    RunRecord._write(DEST / "plan.json", plan)


def run():
    plan = json.loads((DEST / "plan.json").read_text())
    if config() != plan:
        raise ValueError("configuration drift")
    signal.alarm(plan["max_seconds"])
    import mlx.core as mx
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    journal = RunRecord(DEST / "calls.jsonl", {"plan": sha256_file(DEST / "plan.json")})
    count = 0
    for arm in ARMS:
        model, tokenizer = load(
            str(base.MODEL), adapter_path=(str(steps.DEST / "adapter") if arm == "lora" else None)
        )
        for row in rows():
            count += 1
            if count > plan["max_calls"]:
                raise RuntimeError("call cap")
            journal.append(
                {"status": "started", "call": count, "arm": arm, "sample_id": row["sample_id"]}
            )
            started = time.monotonic()
            prompt = tokenizer.apply_chat_template(
                messages(row, arm, plan["demos"]),
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            raw = generate(
                model,
                tokenizer,
                prompt=prompt,
                max_tokens=64,
                sampler=make_sampler(temp=0),
                verbose=False,
            )
            journal.append(
                {
                    "status": "finished",
                    "call": count,
                    "arm": arm,
                    "sample_id": row["sample_id"],
                    "label": base.parse(raw),
                    "raw_output": raw,
                    "latency_ms": (time.monotonic() - started) * 1000,
                    "input_tokens": len(tokenizer.encode(prompt)),
                    "output_tokens_reencoded": len(tokenizer.encode(raw)),
                }
            )
        print(arm, "completed", flush=True)
        model = tokenizer = None
        gc.collect()
        mx.clear_cache()
    journal.complete()
    signal.alarm(0)


def score():
    from experiments.evidence_relation_classifier.v2_compare import journal
    from experiments.evidence_relation_classifier.v2_score import score as classify

    predictions = journal(DEST / "calls.jsonl", 54)
    truth_path = DATA / "golden/dev.jsonl"
    truth = [json.loads(line) for line in truth_path.read_text().splitlines()]
    report = {
        "arms": {},
        "paid_api_calls": 0,
        "actual_model_calls": 54,
        "golden_sha256": sha256_file(truth_path),
        "test_promoted": False,
        "limits": "6 development contrast families, one training seed, nonblind author review",
    }
    for arm in ARMS:
        pred = [p for p in predictions if p["arm"] == arm]
        families = {}
        for family in sorted({r["family"] for r in truth}):
            subset = [r for r in truth if r["family"] == family]
            ids = {r["sample_id"] for r in subset}
            families[family] = classify(subset, [p for p in pred if p["sample_id"] in ids])
        report["arms"][arm] = {
            **classify(truth, pred),
            "families": families,
            "input_tokens": sum(p["input_tokens"] for p in pred),
            "generation_seconds": sum(p["latency_ms"] for p in pred) / 1000,
        }
    RunRecord._write(DEST / "report.json", report)
    print(
        json.dumps(
            {a: {k: v for k, v in r.items() if k != "families"} for a, r in report["arms"].items()},
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run", "score"])
    args = parser.parse_args()
    {"prepare": prepare, "run": run, "score": score}[args.action]()
