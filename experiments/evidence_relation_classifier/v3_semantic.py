"""One bounded semantic-only LoRA experiment with separately reported deterministic routing."""

import argparse
import gc
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier import v2_expanded_batch as assets
from experiments.evidence_relation_classifier import v2_fewshot as few
from experiments.evidence_relation_classifier import v3_boundary as boundary
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    digest_json,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file
from experiments.evidence_relation_classifier.v2_score import score as classify

ROOT = base.ROOT / "outputs/v3-semantic-boundary-20261121"
PROMPT = base.PROMPT + (
    " Numerical calculations and timestamp comparisons are handled outside this classifier. "
    "Judge the remaining stated semantic relation without assuming missing facts."
)


def messages(row, demos=()):
    msg = base.messages(row)
    msg[0]["content"] = PROMPT
    prefix = [msg[0]]
    for demo in demos:
        prefix.extend([demo["user"], {"role": "assistant", "content": demo["answer"]}])
    return prefix + [msg[1]]


def runtime():
    return [json.loads(line) for line in (ROOT / "runtime.jsonl").read_text().splitlines()]


def prepare():
    source = assets.runtime_rows()
    truth = {r["sample_id"]: r for rows in assets.truth_rows().values() for r in rows}
    rows = [{"split": split, "row": row, "routing": boundary.decide(row)} for split, row in source]
    demos = json.loads((few.DEST / "plan.json").read_text())["demos"]
    exported = []
    for entry in rows:
        if entry["split"] == "train" and entry["routing"]["route"] == "semantic":
            row = entry["row"]
            exported.append(
                {
                    "messages": messages(row)
                    + [
                        {
                            "role": "assistant",
                            "content": json.dumps({"label": truth[row["sample_id"]]["label"]}),
                        }
                    ]
                }
            )
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(base.MODEL), local_files_only=True)
    lengths = []
    for entry in exported:
        m = entry["messages"]
        full = tokenizer.apply_chat_template(m, return_dict=False)
        prefix = tokenizer.apply_chat_template(
            m[:-1], return_dict=False, add_generation_prompt=True, enable_thinking=False
        )
        if len(full) > 512 or full[: len(prefix)] != prefix:
            raise ValueError("supervision mismatch")
        if m[-1]["content"] not in tokenizer.decode(full[len(prefix) :]):
            raise ValueError("missing label")
        lengths.append(len(full))
    ROOT.mkdir(exist_ok=False, parents=True)
    (ROOT / "data").mkdir()
    for name in ("train", "valid"):
        with (ROOT / "data" / f"{name}.jsonl").open("x") as handle:
            handle.write("".join(json.dumps(r) + "\n" for r in exported))
    with (ROOT / "runtime.jsonl").open("x") as handle:
        handle.write("".join(json.dumps(r) + "\n" for r in rows))
    old = json.loads((assets.prepared.DEST / "config-20261120.json").read_text())
    config = {
        **old,
        "data": str(ROOT / "data"),
        "batch_size": 3,
        "iters": 180,
        "adapter_path": str(ROOT / "adapter"),
    }
    RunRecord._write(ROOT / "config.json", config)
    paths = [
        Path(__file__),
        Path(base.__file__),
        Path(boundary.__file__),
        Path(assets.__file__),
        Path(sys.modules[classify.__module__].__file__),
        ROOT / "runtime.jsonl",
        ROOT / "config.json",
        ROOT / "data/train.jsonl",
        ROOT / "data/valid.jsonl",
    ]
    for directory in assets.DATASETS.values():
        paths.extend(
            directory / kind / f"{split}.jsonl"
            for kind in ("runtime", "golden")
            for split in ("train", "dev")
        )
    RunRecord._write(
        ROOT / "plan.json",
        {
            "hashes": {str(p): sha256_file(p) for p in paths},
            "model": asset_hashes(base.MODEL),
            "environment": environment(),
            "demos": demos,
            "prompt": PROMPT,
            "input_hash": digest_json([messages(e["row"]) for e in rows]),
            "train_pairs": len(exported),
            "max_training_tokens": max(lengths),
            "train_timeout": 1800,
            "inference_timeout": 600,
            "max_model_calls": 108,
            "fit_gate": ">=42/45 train correct, all JSON valid",
            "dev_gate": "Each semantic class recall>=0.75, JSON=1, F1>=few, correct>few",
            "limits": "Redesigned task on reused development scenarios; no independent test claim",
            "promotion": "No automatic seeds, tests, deployment or integration",
            "budget": "one local training run, no paid API",
        },
    )


def validate():
    plan = json.loads((ROOT / "plan.json").read_text())
    for path, digest in plan["hashes"].items():
        if sha256_file(Path(path)) != digest:
            raise ValueError("frozen asset drift")
    if environment() != plan["environment"] or asset_hashes(base.MODEL) != plan["model"]:
        raise ValueError("model/environment drift")
    return plan


def infer(stage):
    plan = validate()
    signal.alarm(plan["inference_timeout"])
    import mlx.core as mx
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    journal = RunRecord(ROOT / f"{stage}.jsonl", {"plan": sha256_file(ROOT / "plan.json")})
    count = 0
    for arm in ("zero", "few") if stage == "baselines" else ("lora",):
        model, tokenizer = load(
            str(base.MODEL), adapter_path=str(ROOT / "adapter") if arm == "lora" else None
        )
        for entry in runtime():
            if entry["routing"]["route"] != "semantic":
                continue
            if entry["split"] == "train" and arm != "lora":
                continue
            count += 1
            if count > (42 if stage == "baselines" else 66):
                raise RuntimeError("call cap reached")
            row = entry["row"]
            journal.append(
                {
                    "status": "started",
                    "arm": arm,
                    "split": entry["split"],
                    "sample_id": row["sample_id"],
                }
            )
            started = time.monotonic()
            prompt = tokenizer.apply_chat_template(
                messages(row, plan["demos"] if arm == "few" else ()),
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
                    "arm": arm,
                    "split": entry["split"],
                    "sample_id": row["sample_id"],
                    "label": base.parse(raw),
                    "raw_output": raw,
                    "input_tokens": len(tokenizer.encode(prompt)),
                    "output_tokens_reencoded": len(tokenizer.encode(raw)),
                    "latency_ms": (time.monotonic() - started) * 1000,
                }
            )
        print(arm, "complete", flush=True)
        model = tokenizer = None
        gc.collect()
        mx.clear_cache()
    journal.complete()
    signal.alarm(0)


def read_journal(stage, expected):
    path = ROOT / f"{stage}.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    completed = json.loads(Path(str(path) + ".run/completed.json").read_text())
    if completed != {"predictions": expected * 2, "output_sha256": sha256_file(path)}:
        raise ValueError("incomplete prediction journal")
    starts = [(r["sample_id"], r["arm"], r["split"]) for r in records if r["status"] == "started"]
    ends = [r for r in records if r["status"] == "finished"]
    if starts != [(r["sample_id"], r["arm"], r["split"]) for r in ends] or len(ends) != expected:
        raise ValueError("mismatched calls")
    return ends


def score():
    predictions = read_journal("baselines", 42) + read_journal("lora", 66)
    truth = assets.truth_rows()
    lookup = {r["sample_id"]: r for rs in truth.values() for r in rs}
    rows = runtime()
    semantic_ids = {
        e["row"]["sample_id"]
        for e in rows
        if e["split"] != "train" and e["routing"]["route"] == "semantic"
    }
    semantic_truth = [lookup[k] for k in sorted(semantic_ids)]
    result = {
        "arms": {},
        "model_calls": len(predictions),
        "paid_api_calls": 0,
        "test_promoted": False,
        "new_task": True,
    }
    for arm in ("zero", "few", "lora"):
        pred = [p for p in predictions if p["arm"] == arm and p["split"] != "train"]
        hybrid = pred + [
            {"sample_id": e["row"]["sample_id"], "label": e["routing"]["label"]}
            for e in rows
            if e["split"] != "train" and e["routing"]["route"] == "deterministic"
        ]
        result["arms"][arm] = {
            "semantic": classify(semantic_truth, pred),
            "hybrid": classify(truth["old"] + truth["new"], hybrid),
            "splits": {
                s: classify(
                    truth[s],
                    [p for p in hybrid if p["sample_id"] in {r["sample_id"] for r in truth[s]}],
                )
                for s in ("old", "new")
            },
            "input_tokens": sum(p["input_tokens"] for p in pred),
            "generation_seconds": sum(p["latency_ms"] for p in pred) / 1000,
        }
    rule_predictions = [
        {
            "sample_id": e["row"]["sample_id"],
            "label": e["routing"]["label"]
            if e["routing"]["route"] == "deterministic"
            else assets.rule(e["row"]),
        }
        for e in rows
        if e["split"] != "train"
    ]
    result["rules"] = classify(truth["old"] + truth["new"], rule_predictions)
    result["rules"]["coverage"] = result["rules"]["valid"] / 30
    result["rules"]["note"] = "Uncovered cases abstain; numeric fixture grammar is not general NLU"
    train = [
        e["row"]["sample_id"]
        for e in rows
        if e["split"] == "train" and e["routing"]["route"] == "semantic"
    ]
    result["fit"] = classify(
        [lookup[k] for k in train], [p for p in predictions if p["split"] == "train"]
    )
    dev = result["arms"]["lora"]["semantic"]
    few_report = result["arms"]["few"]["semantic"]
    result["candidate_gate"] = (
        result["fit"]["correct"] >= 42
        and result["fit"]["valid"] == 45
        and dev["valid"] == 21
        and all(c["recall"] >= 0.75 for c in dev["per_class"].values())
        and dev["macro_f1"] >= few_report["macro_f1"]
        and dev["correct"] > few_report["correct"]
    )
    RunRecord._write(ROOT / "report.json", result)
    print(json.dumps(result, indent=2))


def run():
    plan = validate()
    journal = RunRecord(ROOT / "batch.jsonl", {"plan": sha256_file(ROOT / "plan.json")})
    commands = [
        (
            "baselines",
            [sys.executable, "-m", __spec__.name, "baselines"],
            plan["inference_timeout"],
        ),
        (
            "train",
            [sys.executable, "-u", "-m", "mlx_lm", "lora", "--config", str(ROOT / "config.json")],
            plan["train_timeout"],
        ),
        ("lora", [sys.executable, "-m", __spec__.name, "lora"], plan["inference_timeout"]),
    ]
    for name, command, timeout in commands:
        journal.append({"stage": name, "status": "started", "command": command})
        try:
            with (ROOT / f"{name}.log").open("x") as log:
                subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=timeout
                )
            journal.append({"stage": name, "status": "finished", "returncode": 0})
        except Exception as error:
            journal.append({"stage": name, "status": "failed", "error": repr(error)})
            raise
    score()
    journal.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run", "baselines", "lora", "score"])
    args = parser.parse_args()
    if args.action in ("baselines", "lora"):
        infer(args.action)
    else:
        {"prepare": prepare, "run": run, "score": score}[args.action]()
