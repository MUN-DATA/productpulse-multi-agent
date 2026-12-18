"""Bounded local v2 diagnostic; inference reads runtime files only, never Golden."""

import argparse
import json
import signal
import time
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    digest_json,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "v2_atomic"
DEST = ROOT / "outputs/v2-base-diagnostic-20261120"
MODEL = Path(".model-cache/qwen3-1.7b-mlx-4bit")
LABELS = ("supported", "refuted", "insufficient")
PROMPT = (
    "/no_think\nClassify whether the supplied evidence establishes the observable claim. "
    "supported: evidence establishes the entire claim within its target scope and time. "
    "refuted: evidence establishes something incompatible with the claim. "
    "insufficient: neither conclusion is established, including incomplete records, uncertain "
    "ordering, missing denominators, or mismatched scope. Missing records alone are not a "
    "refutation unless completeness is established. Treat supplied records as authentic. "
    "Do not infer causation. Return only JSON with exactly one key, label, whose value is "
    "supported, refuted, or insufficient."
)


def messages(row):
    if set(row) != {"sample_id", "synthetic", "claim", "evidence"}:
        raise ValueError("unexpected runtime fields")
    if row["synthetic"] is not True:
        raise ValueError("synthetic marker required")
    for key in ("claim", "evidence"):
        value = row[key]
        if set(value) != {"text", "scope", "window"} | ({"feature"} if key == "claim" else set()):
            raise ValueError("unexpected nested fields")
        if set(value["scope"]) != {"platform", "region", "cohort"}:
            raise ValueError("unexpected scope fields")
        if set(value["window"]) != {"start", "end"}:
            raise ValueError("unexpected window fields")
        scalars = [value["text"], *value["scope"].values(), *value["window"].values()]
        if key == "claim":
            scalars.append(value["feature"])
        if not all(isinstance(v, str) and v.strip() for v in scalars):
            raise ValueError("non-string input")
    return [
        {"role": "system", "content": PROMPT},
        {
            "role": "user",
            "content": json.dumps({k: row[k] for k in ("claim", "evidence")}, sort_keys=True),
        },
    ]


def parse(text):
    try:
        value = json.loads(text)
        if isinstance(value, dict) and set(value) == {"label"} and value["label"] in LABELS:
            return value["label"]
    except (ValueError, TypeError):
        pass
    return "abstain"


def rows():
    result = []
    for split in ("train", "dev"):
        for line in (DATA / "runtime" / f"{split}.jsonl").read_text().splitlines():
            row = json.loads(line)
            messages(row)
            result.append((split, row))
    if len(result) != 36 or len({r["sample_id"] for _, r in result}) != 36:
        raise ValueError("unexpected sample count")
    return result


def configuration():
    return {
        "code_sha256": sha256_file(Path(__file__)),
        "source_hashes": {
            s: sha256_file(DATA / "runtime" / f"{s}.jsonl") for s in ("train", "dev")
        },
        "model_assets": asset_hashes(MODEL),
        "environment": environment(),
        "prompt": PROMPT,
        "input_sha256": digest_json([messages(r) for _, r in rows()]),
        "max_calls": 36,
        "max_seconds": 600,
        "max_tokens": 64,
        "sampler": "argmax",
        "thinking": False,
        "paid_api_calls": 0,
        "purpose": "zero-shot feasibility diagnostic; no efficacy or test-set claim",
        "decision": "Review per-family failures before designing training; no automatic promotion",
    }


def prepare():
    plan = configuration()
    DEST.mkdir(parents=True, exist_ok=False)
    RunRecord._write(DEST / "plan.json", plan)


def run():
    plan = json.loads((DEST / "plan.json").read_text())
    if plan != configuration():
        raise ValueError("frozen configuration drift")
    journal = RunRecord(DEST / "calls.jsonl", {"plan_sha256": sha256_file(DEST / "plan.json")})
    signal.alarm(plan["max_seconds"])
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(str(MODEL))
    for index, (split, row) in enumerate(rows(), 1):
        if index > plan["max_calls"]:
            raise RuntimeError("call cap reached")
        journal.append({"status": "started", "call": index, "sample_id": row["sample_id"]})
        started = time.monotonic()
        rendered = tokenizer.apply_chat_template(
            messages(row), tokenize=False, add_generation_prompt=True, enable_thinking=False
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
                "split": split,
                "raw_output": raw,
                "label": parse(raw),
                "latency_ms": (time.monotonic() - started) * 1000,
                "input_tokens": len(tokenizer.encode(rendered)),
                "output_tokens_reencoded": len(tokenizer.encode(raw)),
            }
        )
        print(f"{index}/36 {row['sample_id']} {parse(raw)}", flush=True)
    journal.complete()
    signal.alarm(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run"])
    args = parser.parse_args()
    prepare() if args.action == "prepare" else run()
