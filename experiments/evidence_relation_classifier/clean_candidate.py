"""Clean-base no-hint development pilot with fail-closed promotion gates."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.metrics import classification_report
from experiments.evidence_relation_classifier.productpulse_ft.predict_local import _messages
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    experiment_root,
    load_jsonl,
    read_jsonl,
    sha256_file,
)

ROOT = experiment_root()
DEST = ROOT / "outputs/clean-base-nohint-pilot-20261120"
MODEL = ".model-cache/qwen3-1.7b-mlx-4bit"


def prepare():
    if DEST.exists():
        raise ValueError("candidate already reserved")
    paths = [ROOT / "data/train.jsonl", ROOT / "data_v2/hard_train.jsonl",
             ROOT / "data/dev.jsonl", ROOT / "data_v2/hard_dev.jsonl"]
    datasets = [load_jsonl(p) for p in paths]
    train, dev = datasets[0] + datasets[1], datasets[2] + datasets[3]
    if {r["scenario_family_id"] for r in train} & {r["scenario_family_id"] for r in dev}:
        raise ValueError("training and dev families overlap")
    DEST.mkdir(parents=True)
    data = DEST / "data"
    data.mkdir()
    for split, rows in (("train", train), ("valid", dev)):
        with (data / f"{split}.jsonl").open("x") as handle:
            for r in rows:
                messages = [*_messages(r, few_shot=False, limitations_profile="remove"),
                            {"role": "assistant", "content": json.dumps({"label": r["label"]})}]
                handle.write(json.dumps({"messages": messages}) + "\n")
    config = {
        "model": MODEL, "train": True, "test": False, "data": str(data),
        "fine_tune_type": "lora", "optimizer": "adamw", "mask_prompt": True,
        "num_layers": -1, "batch_size": 4, "iters": 256, "val_batches": -1,
        "learning_rate": 0.0001, "steps_per_report": 16, "steps_per_eval": 256,
        "grad_accumulation_steps": 4, "adapter_path": str(DEST / "adapter"),
        "save_every": 256, "max_seq_length": 512, "seed": 20261121,
        "lora_parameters": {"rank": 8, "dropout": 0.05, "scale": 2.0},
        "resume_adapter_file": None,
    }
    RunRecord._write(DEST / "config.json", config)
    plan = {
        "status": "development pilot; not an isolated causal ablation",
        "rationale": "Full train-family and rationale coverage, no hint field, fresh base adapter; "
                     "avoid inheriting a selected hint-trained warm-start",
        "train_samples": len(train),
        "train_families": len({r["scenario_family_id"] for r in train}),
        "dev_samples": len(dev), "seed": config["seed"], "epochs": 1,
        "optimizer_updates": 64, "max_training_seconds": 7200,
        "source_hashes": {str(p): sha256_file(p) for p in paths},
        "export_hashes": {str(p): sha256_file(p) for p in data.glob("*.jsonl")},
        "config_sha256": sha256_file(DEST / "config.json"),
        "model_assets": asset_hashes(MODEL), "environment": environment(),
        "code_hashes": {str(p): sha256_file(p) for p in
                        [Path(__file__), *ROOT.joinpath("productpulse_ft").glob("*.py")]},
        "evaluation": "Both development splits without limitations; final checkpoint only",
        "promotion": "Each dev split: contradict and scope_gap recall >= .85, JSON >= .99, "
                     "macro-F1 above same-input rule and few-shot; otherwise stop",
        "after_pilot": "If passing, require two more independent fresh-base seeds and freeze "
                       "test protocol. This runner never opens test or integration.",
        "paid_api_calls": 0,
    }
    RunRecord._write(DEST / "plan.json", plan)
    print(json.dumps({"train": len(train), "dev": len(dev), "plan": str(DEST / "plan.json")}))


def validate(plan):
    for group in ("source_hashes", "export_hashes", "code_hashes"):
        for path, digest in plan[group].items():
            if sha256_file(Path(path)) != digest:
                raise ValueError(f"{group} drift")
    if sha256_file(DEST / "config.json") != plan["config_sha256"]:
        raise ValueError("config drift")
    if environment() != plan["environment"] or asset_hashes(MODEL) != plan["model_assets"]:
        raise ValueError("model/environment drift")


def run():
    plan = json.loads((DEST / "plan.json").read_text())
    validate(plan)
    # Token checks happen before training or allocation of trainable adapter weights.
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    for split in ("train", "valid"):
        for row in read_jsonl(DEST / f"data/{split}.jsonl"):
            full = tokenizer.apply_chat_template(row["messages"], return_dict=False)
            prefix = tokenizer.apply_chat_template(row["messages"][:-1],
                                                     add_generation_prompt=True, return_dict=False)
            if len(full) > 512 or full[:len(prefix)] != prefix:
                raise ValueError("truncation or template mismatch")
    journal = RunRecord(DEST / "batch.jsonl", {"pid": os.getpid(),
                        "plan_sha256": sha256_file(DEST / "plan.json")})
    def execute(name, args, timeout):
        journal.append({"stage": name, "status": "started", "command": args})
        try:
            with (DEST / f"log-{name}.txt").open("x") as log:
                result = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
            journal.append({"stage": name, "status": "finished", "returncode": result.returncode})
            if result.returncode:
                raise RuntimeError(f"{name} failed")
        except Exception as error:
            journal.append({"stage": name, "status": "failed", "error": repr(error)})
            raise
    execute("train", [sys.executable, "-u", "-m", "mlx_lm", "lora", "--config",
                      str(DEST / "config.json")], plan["max_training_seconds"])
    reports = {}
    for split in ("dev", "hard_dev"):
        output = DEST / f"predict-{split}.jsonl"
        execute(split, [sys.executable, "-m",
                       "experiments.evidence_relation_classifier.productpulse_ft.predict_mlx",
                       "--model", MODEL, "--adapter", str(DEST / "adapter"), "--split", split,
                       "--limitations-profile", "remove", "--output", str(output)], 1800)
        source = ROOT / ("data/dev.jsonl" if split == "dev" else "data_v2/hard_dev.jsonl")
        reports[split] = classification_report(load_jsonl(source), read_jsonl(output))
    validate(plan)
    critical = all(m["per_class"]["contradict"]["recall"] >= .85 and
                   m["per_class"]["scope_gap"]["recall"] >= .85 and
                   m["structured_output_valid_rate"] >= .99 for m in reports.values())
    RunRecord._write(DEST / "report.json", {"splits": reports,
                     "critical_gate_pass": critical, "full_promotion": False,
                     "remaining": "baseline audit and three independent seeds; no test allowed",
                     "adapter_assets": asset_hashes(DEST / "adapter")})
    journal.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run"])
    args = parser.parse_args()
    prepare() if args.action == "prepare" else run()
