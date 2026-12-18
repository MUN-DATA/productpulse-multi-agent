"""One frozen final-adapter development replay; not an independent test."""

import argparse
import json
import signal
import time
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier import v2_steps as steps
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    digest_json,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

DEST = base.ROOT / "outputs/v2-72steps-dev-20261121"


def rows():
    return [row for split, row in base.rows() if split == "dev"]


def config():
    return {
        "model": asset_hashes(base.MODEL),
        "adapter": asset_hashes(steps.DEST / "adapter"),
        "environment": environment(),
        "code": sha256_file(Path(__file__)),
        "base_code": sha256_file(Path(base.__file__)),
        "runtime": sha256_file(base.DATA / "runtime/dev.jsonl"),
        "inputs": digest_json([base.messages(r) for r in rows()]),
        "max_calls": 12,
        "max_seconds": 300,
        "max_tokens": 64,
        "sampler": "argmax",
        "thinking": False,
        "selection": "Final 72-step adapter; no checkpoint search",
        "interpretation": "Exploratory development comparison, not independent test",
        "decision": "Report all classes and failures; no automatic retraining/test promotion",
    }


def prepare():
    fit_report = json.loads((steps.DEST / "report.json").read_text())
    if not fit_report["fit_screen_pass"]:
        raise ValueError("training fit not established")
    plan = config()
    DEST.mkdir(exist_ok=False, parents=True)
    RunRecord._write(DEST / "plan.json", plan)


def run():
    plan = json.loads((DEST / "plan.json").read_text())
    if plan != config() or len(rows()) != 12:
        raise ValueError("configuration drift")
    journal = RunRecord(DEST / "calls.jsonl", {"plan": sha256_file(DEST / "plan.json")})
    signal.alarm(plan["max_seconds"])
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(str(base.MODEL), adapter_path=str(steps.DEST / "adapter"))
    for index, row in enumerate(rows(), 1):
        journal.append({"status": "started", "call": index, "sample_id": row["sample_id"]})
        started = time.monotonic()
        prompt = tokenizer.apply_chat_template(
            base.messages(row), tokenize=False, add_generation_prompt=True, enable_thinking=False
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
                "call": index,
                "sample_id": row["sample_id"],
                "label": base.parse(raw),
                "raw_output": raw,
                "latency_ms": (time.monotonic() - started) * 1000,
                "input_tokens": len(tokenizer.encode(prompt)),
                "output_tokens_reencoded": len(tokenizer.encode(raw)),
            }
        )
    journal.complete()
    signal.alarm(0)


def score():
    from experiments.evidence_relation_classifier.v2_compare import journal
    from experiments.evidence_relation_classifier.v2_score import score as classify

    predictions = journal(DEST / "calls.jsonl", 12)
    path = base.DATA / "golden/dev.jsonl"
    truth = [json.loads(line) for line in path.read_text().splitlines()]
    report = classify(truth, predictions)
    by_id = {p["sample_id"]: p for p in predictions}
    report.update(
        {
            "failures": [
                {**r, "prediction": by_id[r["sample_id"]]["label"]}
                for r in truth
                if r["label"] != by_id[r["sample_id"]]["label"]
            ],
            "golden_sha256": sha256_file(path),
            "paid_api_calls": 0,
            "input_tokens": sum(p["input_tokens"] for p in predictions),
            "generation_seconds": sum(p["latency_ms"] for p in predictions) / 1000,
            "test_promoted": False,
        }
    )
    RunRecord._write(DEST / "report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run", "score"])
    args = parser.parse_args()
    {"prepare": prepare, "run": run, "score": score}[args.action]()
