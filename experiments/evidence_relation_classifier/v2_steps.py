"""Fresh-base 72-update counterpart to the preserved 24-update fit diagnostic."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier import v2_fit as fit
from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

ORIGINAL = fit.DEST
DEST = fit.base.ROOT / "outputs/v2-training-fit-72steps-20261120"


def prepare():
    old_plan = fit.validate()
    config = json.loads((ORIGINAL / "config.json").read_text())
    # Same fresh base, optimizer initialization, seed, batches and evaluation/save cadence.
    config.update(iters=72, adapter_path=str(DEST / "adapter"))
    DEST.mkdir(parents=True, exist_ok=False)
    RunRecord._write(DEST / "config.json", config)
    plan = dict(old_plan)
    plan.update(epochs=12, optimizer_updates=72, training_timeout_seconds=1200)
    plan["hashes"] = {
        **old_plan["hashes"],
        str(DEST / "config.json"): sha256_file(DEST / "config.json"),
        str(Path(__file__)): sha256_file(Path(__file__)),
    }
    plan["comparison"] = "Only iteration count changes; output path differs; same source export"
    plan["checkpoint_rule"] = "Only final 72-step replay is scored; no best-checkpoint selection"
    RunRecord._write(DEST / "plan.json", plan)


def predict():
    fit.DEST = DEST
    fit.predict()


def run():
    fit.DEST = DEST
    plan = fit.validate()
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(fit.base.MODEL), local_files_only=True)
    for line in (ORIGINAL / "data/train.jsonl").read_text().splitlines():
        messages = json.loads(line)["messages"]
        full = tokenizer.apply_chat_template(messages, return_dict=False)
        prefix = tokenizer.apply_chat_template(
            messages[:-1], return_dict=False, add_generation_prompt=True, enable_thinking=False
        )
        if len(full) > 512 or full[: len(prefix)] != prefix:
            raise ValueError("template mismatch")
        if messages[-1]["content"] not in tokenizer.decode(full[len(prefix) :]):
            raise ValueError("missing supervision")
    journal = RunRecord(DEST / "batch.jsonl", {"plan": sha256_file(DEST / "plan.json")})
    commands = [
        (
            "train",
            [sys.executable, "-u", "-m", "mlx_lm", "lora", "--config", str(DEST / "config.json")],
            plan["training_timeout_seconds"],
        ),
        (
            "predict",
            [sys.executable, "-m", "experiments.evidence_relation_classifier.v2_steps", "predict"],
            plan["inference_timeout_seconds"],
        ),
    ]
    for name, command, timeout in commands:
        journal.append({"stage": name, "status": "started"})
        try:
            with (DEST / f"{name}.log").open("x") as log:
                subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=timeout, check=True
                )
            journal.append({"stage": name, "status": "finished", "returncode": 0})
        except Exception as error:
            journal.append({"stage": name, "status": "failed", "error": repr(error)})
            raise
    journal.complete()
    from experiments.evidence_relation_classifier import v2_fit_score

    v2_fit_score.main()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run", "predict"])
    args = parser.parse_args()
    {"prepare": prepare, "run": run, "predict": predict}[args.action]()
