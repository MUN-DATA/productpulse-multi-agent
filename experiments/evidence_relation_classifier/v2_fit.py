"""Small training-fit diagnostic, not generalization or test-set evaluation."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

DEST = base.ROOT / "outputs/v2-training-fit-20261120"


def prepare():
    rows = [r for split, r in base.rows() if split == "train"]
    truth_path = base.DATA / "golden/train.jsonl"
    truth = {
        r["sample_id"]: r["label"] for r in map(json.loads, truth_path.read_text().splitlines())
    }
    exported = [
        {
            "messages": base.messages(r)
            + [{"role": "assistant", "content": json.dumps({"label": truth[r["sample_id"]]})}]
        }
        for r in rows
    ]
    DEST.mkdir(parents=True, exist_ok=False)
    (DEST / "data").mkdir()
    for split in ("train", "valid"):
        # Intentionally same examples: fit check only, never called held-out validation.
        with (DEST / "data" / f"{split}.jsonl").open("x") as handle:
            for row in exported:
                handle.write(json.dumps(row) + "\n")
    config = {
        "model": str(base.MODEL),
        "train": True,
        "test": False,
        "data": str(DEST / "data"),
        "fine_tune_type": "lora",
        "optimizer": "adamw",
        "mask_prompt": True,
        "num_layers": -1,
        "batch_size": 4,
        "iters": 24,
        "val_batches": -1,
        "learning_rate": 0.0001,
        "steps_per_report": 6,
        "steps_per_eval": 24,
        "grad_accumulation_steps": 1,
        "adapter_path": str(DEST / "adapter"),
        "save_every": 24,
        "max_seq_length": 512,
        "seed": 20261120,
        "lora_parameters": {"rank": 8, "dropout": 0.05, "scale": 2.0},
        "resume_adapter_file": None,
    }
    RunRecord._write(DEST / "config.json", config)
    paths = [
        Path(__file__),
        Path(base.__file__),
        truth_path,
        base.DATA / "runtime/train.jsonl",
        DEST / "config.json",
        DEST / "data/train.jsonl",
        DEST / "data/valid.jsonl",
    ]
    RunRecord._write(
        DEST / "plan.json",
        {
            "hashes": {str(p): sha256_file(p) for p in paths},
            "model": asset_hashes(base.MODEL),
            "environment": environment(),
            "train_pairs": 24,
            "epochs": 4,
            "optimizer_updates": 24,
            "training_timeout_seconds": 900,
            "inference_timeout_seconds": 300,
            "fit_screen": "24/24 valid and at least 22/24 correct; descriptive train-fit screen only",
            "decision": "No dev/test promotion. Failure prompts pipeline/data diagnosis, not auto-retry",
            "limits": "valid duplicates train intentionally; no generalization claim; one seed",
            "paid_api_calls": 0,
        },
    )


def validate():
    plan = json.loads((DEST / "plan.json").read_text())
    if plan["model"] != asset_hashes(base.MODEL) or plan["environment"] != environment():
        raise ValueError("model/environment drift")
    for path, digest in plan["hashes"].items():
        if sha256_file(Path(path)) != digest:
            raise ValueError("asset drift")
    return plan


def predict():
    import signal

    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    plan = validate()
    signal.alarm(plan["inference_timeout_seconds"])
    journal = RunRecord(DEST / "predictions.jsonl", {"adapter": asset_hashes(DEST / "adapter")})
    model, tokenizer = load(str(base.MODEL), adapter_path=str(DEST / "adapter"))
    for split, row in base.rows():
        if split != "train":
            continue
        journal.append({"status": "started", "sample_id": row["sample_id"]})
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
                "sample_id": row["sample_id"],
                "label": base.parse(raw),
                "raw_output": raw,
                "latency_ms": (time.monotonic() - started) * 1000,
            }
        )
    journal.complete()
    signal.alarm(0)


def run():
    plan = validate()
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(base.MODEL), local_files_only=True)
    lengths = []
    for line in (DEST / "data/train.jsonl").read_text().splitlines():
        row = json.loads(line)
        full = tokenizer.apply_chat_template(row["messages"], return_dict=False)
        prefix = tokenizer.apply_chat_template(
            row["messages"][:-1],
            return_dict=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        if len(full) > 512 or full[: len(prefix)] != prefix:
            raise ValueError("template mismatch or truncated supervision")
        tail = tokenizer.decode(full[len(prefix) :])
        if row["messages"][-1]["content"] not in tail:
            raise ValueError("missing supervised label")
        lengths.append(len(full))
    journal = RunRecord(
        DEST / "batch.jsonl",
        {"plan": sha256_file(DEST / "plan.json"), "max_training_tokens": max(lengths)},
    )
    commands = [
        (
            "train",
            [sys.executable, "-u", "-m", "mlx_lm", "lora", "--config", str(DEST / "config.json")],
            plan["training_timeout_seconds"],
        ),
        (
            "predict",
            [sys.executable, "-m", "experiments.evidence_relation_classifier.v2_fit", "predict"],
            plan["inference_timeout_seconds"],
        ),
    ]
    for name, command, timeout in commands:
        journal.append({"stage": name, "status": "started", "command": command})
        try:
            with (DEST / f"{name}.log").open("x") as log:
                result = subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=timeout, check=True
                )
            journal.append({"stage": name, "status": "finished", "returncode": result.returncode})
        except Exception as error:
            journal.append({"stage": name, "status": "failed", "error": repr(error)})
            raise
    journal.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run", "predict"])
    args = parser.parse_args()
    {"prepare": prepare, "run": run, "predict": predict}[args.action]()
