"""Paired fresh-base training experiment with identical batches and bounded execution."""

import argparse
import json
import os
import signal
import subprocess
import sys
import types
from functools import partial
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.metrics import classification_report
from experiments.evidence_relation_classifier.productpulse_ft.predict_local import _messages
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    load_jsonl,
    read_jsonl,
    sha256_file,
)
from experiments.evidence_relation_classifier.relation_diversity import build
from experiments.evidence_relation_classifier.train_field_ablation import ROOT, shared_schedule

DEST = ROOT / "outputs/relation-diversity-pair-20261120"
MODEL = ".model-cache/qwen3-1.7b-mlx-4bit"
SEED = 20261121


def prepare():
    from transformers import AutoTokenizer
    if DEST.exists():
        raise ValueError("experiment already reserved")
    original, rewritten, ancestry = build()
    valid = load_jsonl(ROOT / "data/dev.jsonl") + load_jsonl(ROOT / "data_v2/hard_dev.jsonl")
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    exports, lengths = {}, {}
    for arm, rows in (("control", original), ("diverse", rewritten)):
        exports[arm], lengths[arm] = {}, {}
        for split, source in (("train", rows), ("valid", valid)):
            exports[arm][split] = []
            lengths[arm][split] = []
            for row in source:
                messages = [*_messages(row, few_shot=False, limitations_profile="remove"),
                            {"role": "assistant", "content": json.dumps({"label": row["label"]})}]
                tokens = tokenizer.apply_chat_template(messages, return_dict=False)
                prefix = tokenizer.apply_chat_template(messages[:-1], add_generation_prompt=True,
                                                        return_dict=False)
                if len(tokens) > 512 or tokens[:len(prefix)] != prefix:
                    raise ValueError("truncation or prefix mismatch")
                exports[arm][split].append({"messages": messages})
                lengths[arm][split].append(len(tokens))
    schedule = {s: shared_schedule(lengths["control"][s], lengths["diverse"][s], seed=SEED)
                for s in ("train", "valid")}
    DEST.mkdir(parents=True)
    for arm, splits in exports.items():
        (DEST / arm).mkdir()
        for split, rows in splits.items():
            with (DEST / arm / f"{split}.jsonl").open("x") as handle:
                for row in rows:
                    handle.write(json.dumps(row) + "\n")
    RunRecord._write(DEST / "ancestry.json", ancestry)
    sources = [ROOT / "data/train.jsonl", ROOT / "data_v2/hard_train.jsonl",
               ROOT / "data/dev.jsonl", ROOT / "data_v2/hard_dev.jsonl"]
    code = [Path(__file__), ROOT / "relation_diversity.py", ROOT / "train_field_ablation.py",
            *ROOT.joinpath("productpulse_ft").glob("*.py")]
    plan = {
        "hypothesis": "Training relation-expression diversity improves boundary generalization",
        "limitations": "Synthetic replacement observations, not strictly identical paraphrases; "
                       "development results, single paired seed, no independent human review",
        "sample_count": len(original), "rewritten_count": len(ancestry),
        "family_count": len({r["scenario_family_id"] for r in original}),
        "seed": SEED, "iterations": 256, "optimizer_updates": 64,
        "model": MODEL, "model_assets": asset_hashes(MODEL), "environment": environment(),
        "schedule": schedule, "learning_rate": .0001,
        "lora": {"rank": 8, "scale": 2.0, "dropout": .05},
        "sample_ids": {"train": [r["sample_id"] for r in original],
                       "valid": [r["sample_id"] for r in valid]},
        "files": {str(p): sha256_file(p) for p in
                  [*sources, *code, *DEST.glob("*/*.jsonl"), DEST / "ancestry.json"]},
        "training_timeout_seconds": 7200,
        "assessment": "Final checkpoint, both unchanged development splits without limitations",
        "promotion": "No automatic heldout evaluation; requires critical recall .85, JSON .99, "
                     "fair baselines and independent seed validation",
    }
    RunRecord._write(DEST / "plan.json", plan)
    print(json.dumps({"samples": len(original), "rewritten": len(ancestry), "plan": str(DEST)}))


def validate(plan):
    for path, digest in plan["files"].items():
        if sha256_file(Path(path)) != digest:
            raise ValueError("asset drift: " + path)
    if environment() != plan["environment"] or asset_hashes(MODEL) != plan["model_assets"]:
        raise ValueError("environment/model drift")


def train(arm):
    plan = json.loads((DEST / "plan.json").read_text())
    validate(plan)
    if (DEST / f"adapter-{arm}").exists():
        raise ValueError("adapter exists")
    record = RunRecord(DEST / f"train-{arm}.jsonl", {"arm": arm,
                        "plan_sha256": sha256_file(DEST / "plan.json")})
    import mlx.core as mx
    import numpy as np
    from mlx_lm import lora
    from mlx_lm.tuner import trainer

    def batches(dataset, batch_size, max_seq_length, loop=False, seed=None, comm_group=None):
        if batch_size != 4 or max_seq_length != 512 or (comm_group and comm_group.size() != 1):
            raise ValueError("unexpected batch configuration")
        split = "train" if loop else "valid"
        if len(dataset) != len(plan["sample_ids"][split]):
            raise ValueError("dataset size drift")
        for index, spec in enumerate(plan["schedule"][split]):
            array = np.zeros((4, spec["width"]), np.int32)
            spans = []
            for position, i in enumerate(spec["indices"]):
                tokens, offset = dataset[i]
                if len(tokens) > spec["width"] or not 0 < offset < len(tokens):
                    raise ValueError("invalid supervision or truncation")
                array[position, :len(tokens)] = tokens
                spans.append((offset, len(tokens)))
            record.append({"split": split, "batch": index, **spec})
            yield mx.array(array), mx.array(spans)

    lora.train = partial(trainer.train, iterate_batches=batches)
    config = dict(lora.CONFIG_DEFAULTS)
    config.update(model=MODEL, train=True, test=False, data=str(DEST / arm),
                  fine_tune_type="lora", optimizer="adamw", mask_prompt=True, num_layers=-1,
                  batch_size=4, iters=256, val_batches=-1, learning_rate=plan["learning_rate"],
                  steps_per_report=16, steps_per_eval=256, grad_accumulation_steps=4,
                  adapter_path=str(DEST / f"adapter-{arm}"), save_every=256, max_seq_length=512,
                  seed=SEED, lora_parameters=plan["lora"], resume_adapter_file=None)
    signal.alarm(plan["training_timeout_seconds"])
    lora.run(types.SimpleNamespace(**config))
    signal.alarm(0)
    validate(plan)
    record.complete()


def batch():
    plan = json.loads((DEST / "plan.json").read_text())
    validate(plan)
    record = RunRecord(DEST / "batch.jsonl", {"pid": os.getpid(),
                        "plan_sha256": sha256_file(DEST / "plan.json")})
    def execute(name, command, timeout):
        record.append({"stage": name, "status": "started", "command": command})
        try:
            with (DEST / f"log-{name}.txt").open("x") as log:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                                        timeout=timeout)
            record.append({"stage": name, "status": "finished", "returncode": result.returncode})
            if result.returncode:
                raise RuntimeError(name + " failed")
        except Exception as error:
            record.append({"stage": name, "status": "failed", "error": repr(error)})
            raise
    for arm in ("control", "diverse"):
        execute("train-" + arm, [sys.executable, "-u", "-m",
                "experiments.evidence_relation_classifier.run_relation_diversity",
                "train", "--arm", arm], 7300)
    reports = {}
    for arm in ("control", "diverse"):
        reports[arm] = {}
        # Verify actual training batch identities, not only the planned iterator.
        trace = read_jsonl(DEST / f"train-{arm}.jsonl")
        for split, repetitions in (("train", 1), ("valid", 2)):
            expected = [{"split": split, "batch": i, **s}
                        for i, s in enumerate(plan["schedule"][split])] * repetitions
            if [r for r in trace if r["split"] == split] != expected:
                raise ValueError("actual batch sequence mismatch")
        for split in ("dev", "hard_dev"):
            output = DEST / f"predict-{arm}-{split}.jsonl"
            execute(f"{arm}-{split}", [sys.executable, "-m",
                    "experiments.evidence_relation_classifier.productpulse_ft.predict_mlx",
                    "--model", MODEL, "--adapter", str(DEST / f"adapter-{arm}"),
                    "--split", split, "--limitations-profile", "remove", "--output", str(output)],
                    1800)
            source = ROOT / ("data/dev.jsonl" if split == "dev" else "data_v2/hard_dev.jsonl")
            reports[arm][split] = classification_report(load_jsonl(source), read_jsonl(output))
    validate(plan)
    RunRecord._write(DEST / "report.json", {"arms": reports, "promoted": False,
                     "note": "single paired seed, development only; no automatic test/integration",
                     "adapter_assets": {a: asset_hashes(DEST / f"adapter-{a}")
                                        for a in ("control", "diverse")}})
    record.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "train", "batch"])
    parser.add_argument("--arm", choices=["control", "diverse"])
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    elif args.action == "batch":
        batch()
    elif args.arm:
        train(args.arm)
    else:
        parser.error("train requires --arm")
