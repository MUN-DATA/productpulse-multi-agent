"""A bounded paired warm-start experiment; never reads frozen test datasets."""

import argparse
import json
import random
import signal
import time
import types
from functools import partial
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.export_mlx_v3 import _balanced_replay
from experiments.evidence_relation_classifier.productpulse_ft.predict_local import _messages
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    experiment_root,
    load_jsonl,
    sha256_file,
)

ROOT = experiment_root()
DEST = ROOT / "outputs/train-field-ablation-20261120-v3"
MODEL = ".model-cache/qwen3-1.7b-mlx-4bit"
START = ROOT / "adapters/mlx-1.7b-v1-seed-20261117-epoch1"
SEED = 20261120


def shared_schedule(left_lengths, right_lengths, seed=SEED):
    if len(left_lengths) != len(right_lengths) or len(left_lengths) % 4:
        raise ValueError("paired sizes must match and be divisible by four")
    indices = list(range(len(left_lengths)))
    random.Random(seed).shuffle(indices)
    batches = []
    for offset in range(0, len(indices), 4):
        group = indices[offset:offset + 4]
        longest = max(max(left_lengths[i], right_lengths[i]) for i in group)
        if longest > 512:
            raise ValueError("training sequence exceeds frozen length")
        batches.append({"indices": group, "width": min(512, 1 + 32 * ((longest + 31) // 32))})
    return batches


def prepare():
    from transformers import AutoTokenizer

    if DEST.exists():
        raise ValueError("experiment directory already exists; never overwrite")
    paths = [ROOT / "data/train.jsonl", ROOT / "data_v4/remediation_train.jsonl",
             ROOT / "data/dev.jsonl"]
    train = _balanced_replay(load_jsonl(paths[0]), per_label=64) + load_jsonl(paths[1])
    rows = {"train": train, "valid": load_jsonl(paths[2])}
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    exports, lengths = {}, {}
    for profile in ("keep", "remove"):
        exports[profile], lengths[profile] = {}, {}
        for split, examples in rows.items():
            messages = [{"messages": [*_messages(r, few_shot=False,
                                                  limitations_profile=profile),
                                      {"role": "assistant",
                                       "content": json.dumps({"label": r["label"]},
                                                             sort_keys=True)}]}
                        for r in examples]
            exports[profile][split] = messages
            lengths[profile][split] = [len(tokenizer.apply_chat_template(
                m["messages"], return_dict=False)) for m in messages]
    schedules = {s: shared_schedule(lengths["keep"][s], lengths["remove"][s]) for s in rows}
    DEST.mkdir(parents=True)
    for profile, splits in exports.items():
        directory = DEST / profile
        directory.mkdir()
        for split, messages in splits.items():
            with (directory / f"{split}.jsonl").open("x") as handle:
                for message in messages:
                    handle.write(json.dumps(message, ensure_ascii=False) + "\n")
        # Both validation losses use the same no-hint payload, never select checkpoints by loss.
        if profile == "keep":
            # Validation is stored separately to keep training field as the sole changed factor.
            common = exports["remove"]["valid"]
            (directory / "valid.jsonl").write_text(
                "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in common))
    plan = {
        "hypothesis": "Removing limitations during one fixed warm-start epoch improves no-hint dev",
        "scope": "paired single-seed pilot; not a clean from-base training or held-out test",
        "model": MODEL, "start_adapter": str(START), "seed": SEED,
        "iterations": 96, "optimizer_updates": 24, "batch_size": 4,
        "learning_rate": 0.00002, "grad_accumulation_steps": 4,
        "lora_parameters": {"rank": 8, "dropout": 0.05, "scale": 2.0},
        "schedule": schedules,
        "sample_ids": {s: [r["sample_id"] for r in examples] for s, examples in rows.items()},
        "source_hashes": {str(p): sha256_file(p) for p in paths},
        "data_hashes": {str(p.relative_to(DEST)): sha256_file(p)
                        for p in DEST.glob("*/*.jsonl")},
        "model_assets": asset_hashes(MODEL), "start_assets": asset_hashes(START),
        "code_hashes": {str(p): sha256_file(p) for p in [Path(__file__),
                        *ROOT.joinpath("productpulse_ft").glob("*.py")]},
        "environment": environment(),
        "assessment": "Final checkpoints only, 192 dev + 96 hard_dev per arm, both remove",
        "decision": "Report paired effects; require critical recalls >=.85 and JSON>=.99; "
                    "baselines and three independent seeds still required",
        "timeout_seconds_per_training_arm": 3600,
        "paid_api_calls": 0,
    }
    RunRecord._write(DEST / "plan.json", plan)
    print(json.dumps({"plan": str(DEST / "plan.json"), "train_pairs": len(train),
                      "iterations_per_arm": 96, "optimizer_updates_per_arm": 24}))


def validate_plan(plan):
    for name, digest in plan["source_hashes"].items():
        if sha256_file(Path(name)) != digest:
            raise ValueError("source drift")
    for name, digest in plan["data_hashes"].items():
        if sha256_file(DEST / name) != digest:
            raise ValueError("export drift")
    for name, digest in plan["code_hashes"].items():
        if sha256_file(Path(name)) != digest:
            raise ValueError("code drift")
    if asset_hashes(MODEL) != plan["model_assets"] or asset_hashes(START) != plan["start_assets"]:
        raise ValueError("weight drift")
    if environment() != plan["environment"]:
        raise ValueError("environment drift")


def run(profile):
    plan = json.loads((DEST / "plan.json").read_text())
    validate_plan(plan)
    adapter = DEST / f"adapter-{profile}"
    if adapter.exists():
        raise ValueError("adapter output exists")
    journal = RunRecord(DEST / f"train-{profile}.jsonl",
                        {"plan_sha256": sha256_file(DEST / "plan.json"), "profile": profile})
    import mlx.core as mx
    import numpy as np
    from mlx_lm import lora
    from mlx_lm.tuner import trainer

    def batches(dataset, batch_size, max_seq_length, loop=False, seed=None, comm_group=None):
        if batch_size != 4 or max_seq_length != 512 or (comm_group and comm_group.size() != 1):
            raise ValueError("unexpected batching configuration")
        split = "train" if loop else "valid"
        if len(dataset) != len(plan["sample_ids"][split]):
            raise ValueError("dataset length differs from plan")
        for batch_index, spec in enumerate(plan["schedule"][split]):
            array = np.zeros((4, spec["width"]), np.int32)
            spans = []
            for position, index in enumerate(spec["indices"]):
                tokens, offset = dataset[index]
                if len(tokens) > spec["width"] or not 0 < offset < len(tokens):
                    raise ValueError("invalid supervision span or unexpected truncation")
                array[position, :len(tokens)] = tokens
                spans.append((offset, len(tokens)))
            journal.append({"split": split, "batch": batch_index, "indices": spec["indices"],
                            "width": spec["width"]})
            yield mx.array(array), mx.array(spans)

    # train's default argument captures the original iterator at definition time.
    # Bind explicitly; changing trainer.iterate_batches alone would have no effect.
    lora.train = partial(trainer.train, iterate_batches=batches)
    config = dict(lora.CONFIG_DEFAULTS)
    config.update(model=MODEL, train=True, test=False, data=str(DEST / profile),
                  fine_tune_type="lora", optimizer="adamw", mask_prompt=True, num_layers=-1,
                  batch_size=4, iters=96, val_batches=-1, learning_rate=plan["learning_rate"],
                  steps_per_report=16, steps_per_eval=96, grad_accumulation_steps=4,
                  adapter_path=str(adapter), save_every=96, max_seq_length=512, seed=SEED,
                  lora_parameters=plan["lora_parameters"],
                  resume_adapter_file=str(START / "adapters.safetensors"))
    started = time.monotonic()
    signal.alarm(plan["timeout_seconds_per_training_arm"])
    lora.run(types.SimpleNamespace(**config))
    signal.alarm(0)
    validate_plan(plan)
    RunRecord._write(DEST / f"result-{profile}.json",
                     {"elapsed_seconds": time.monotonic() - started,
                      "peak_memory_bytes": mx.get_peak_memory(),
                      "adapter_assets": asset_hashes(adapter)})
    journal.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run"])
    parser.add_argument("--profile", choices=["keep", "remove"])
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    elif args.profile:
        run(args.profile)
    else:
        parser.error("run requires --profile")
