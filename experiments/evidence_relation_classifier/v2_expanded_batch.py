"""Bounded seed runner; inference, training and evaluation stages remain separate."""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier import v2_expanded_prepare as prepared
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file
from experiments.evidence_relation_classifier.v2_score import score as classify

ROOT = base.ROOT / "outputs/v2-expanded-batch-20261121"
DATASETS = {"old": base.DATA, "new": base.ROOT / "v2_expanded"}


def runtime_rows():
    result = []
    for name, directory in DATASETS.items():
        for split in ("train", "dev"):
            for line in (directory / "runtime" / f"{split}.jsonl").read_text().splitlines():
                row = json.loads(line)
                base.messages(row)
                result.append(("train" if split == "train" else name, row))
    return result


def rule(row):
    """Metadata-only partial baseline; no semantic guesses or label lookup."""
    base.messages(row)
    a, b = row["claim"], row["evidence"]
    for key in ("platform", "region", "cohort"):
        left, right = a["scope"][key], b["scope"][key]
        if left != right and not {left, right} & {"all", "unknown", "task_defined_target"}:
            return "insufficient"
    start, end = [
        datetime.fromisoformat(a["window"][k].replace("Z", "+00:00")) for k in ("start", "end")
    ]
    other_start, other_end = [
        datetime.fromisoformat(b["window"][k].replace("Z", "+00:00")) for k in ("start", "end")
    ]
    if end <= other_start or other_end <= start:
        return "insufficient"
    return "abstain"


def truth_rows():
    result = {"train": [], "old": [], "new": []}
    for name, directory in DATASETS.items():
        for split in ("train", "dev"):
            result["train" if split == "train" else name].extend(
                json.loads(line)
                for line in (directory / "golden" / f"{split}.jsonl").read_text().splitlines()
            )
    return result


def gate(reports, baselines):
    train = reports["train"]
    fit = train["valid"] == 60 and train["correct"] >= 55
    checks = [
        reports[s]["missing"] == 0
        and reports[s]["valid"] == reports[s]["pairs"]
        and all(c["recall"] >= 0.75 for c in reports[s]["per_class"].values())
        and reports[s]["macro_f1"] >= baselines[s]
        for s in ("old", "new")
    ]
    return (
        fit and all(checks) and any(reports[s]["macro_f1"] > baselines[s] for s in ("old", "new"))
    )


def prepare():
    plan = json.loads((prepared.DEST / "plan.json").read_text())
    for path, digest in plan["source_hashes"].items():
        if sha256_file(Path(path)) != digest:
            raise ValueError("prepared training asset drift")
    if plan["model"] != asset_hashes(base.MODEL) or plan["environment"] != environment():
        raise ValueError("environment drift")
    old_path = base.ROOT / "outputs/v2-fewshot-diagnostic-20261120/comparison.json"
    new_path = base.ROOT / "outputs/v2-transfer-20261121/report.json"
    baselines = {
        "old": json.loads(old_path.read_text())["arms"]["few_shot"]["macro_f1"],
        "new": json.loads(new_path.read_text())["arms"]["few"]["macro_f1"],
    }
    paths = [
        Path(__file__),
        Path(base.__file__),
        Path(prepared.__file__),
        Path(sys.modules[classify.__module__].__file__),
        old_path,
        new_path,
        prepared.DEST / "plan.json",
    ]
    for directory in DATASETS.values():
        paths.extend(
            directory / kind / f"{split}.jsonl"
            for kind in ("runtime", "golden")
            for split in ("train", "dev")
        )
    ROOT.mkdir(exist_ok=False, parents=True)
    truth = truth_rows()
    rules = {}
    for split in truth:
        predictions = [
            {"sample_id": row["sample_id"], "label": rule(row)}
            for s, row in runtime_rows()
            if s == split
        ]
        report = classify(truth[split], predictions)
        covered = report["valid"]
        rules[split] = {
            **report,
            "coverage": covered / report["pairs"],
            "conditional_accuracy": report["correct"] / covered if covered else None,
            "note": "abstain is unsupported, not a malformed JSON response",
        }
    RunRecord._write(ROOT / "rules.json", rules)
    RunRecord._write(
        ROOT / "plan.json",
        {
            "hashes": {str(p): sha256_file(p) for p in paths},
            "prepared": plan,
            "baselines": baselines,
            "seeds": list(prepared.SEEDS),
            "train_timeout": 1800,
            "inference_timeout": 600,
            "max_model_calls_per_seed": 90,
            "max_tokens": 64,
            "training_fit_screen": ">=55/60 correct and 60/60 valid",
            "pilot_policy": "First seed must pass before remaining seeds; failure stops batch",
            "test_policy": "No independent test or integration execution",
            "rule_limitation": "Metadata-only partial baseline; no broad semantic coverage",
        },
    )


def validate():
    plan = json.loads((ROOT / "plan.json").read_text())
    for path, digest in {**plan["hashes"], **plan["prepared"]["source_hashes"]}.items():
        if sha256_file(Path(path)) != digest:
            raise ValueError("frozen asset drift")
    if (
        asset_hashes(base.MODEL) != plan["prepared"]["model"]
        or environment() != plan["prepared"]["environment"]
    ):
        raise ValueError("model/environment drift")
    return plan


def infer(seed):
    import signal

    plan = validate()
    signal.alarm(plan["inference_timeout"])
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    destination = ROOT / str(seed)
    adapter = prepared.DEST / f"adapter-{seed}"
    journal = RunRecord(destination / "predictions.jsonl", {"adapter": asset_hashes(adapter)})
    model, tokenizer = load(str(base.MODEL), adapter_path=str(adapter))
    for index, (split, row) in enumerate(runtime_rows(), 1):
        if index > plan["max_model_calls_per_seed"]:
            raise RuntimeError("call cap reached")
        journal.append({"status": "started", "sample_id": row["sample_id"], "split": split})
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
                "split": split,
                "label": base.parse(raw),
                "raw_output": raw,
                "input_tokens": len(tokenizer.encode(prompt)),
                "latency_ms": (time.monotonic() - started) * 1000,
            }
        )
    journal.complete()
    signal.alarm(0)


def run(seed):
    plan = validate()
    position = plan["seeds"].index(seed)
    for earlier in plan["seeds"][:position]:
        if not json.loads((ROOT / str(earlier) / "report.json").read_text())["gate_pass"]:
            raise ValueError("earlier seed failed; do not repeat a blocked candidate")
    destination = ROOT / str(seed)
    destination.mkdir(exist_ok=False)
    journal = RunRecord(destination / "batch.jsonl", {"plan": sha256_file(ROOT / "plan.json")})
    commands = [
        (
            "train",
            [
                sys.executable,
                "-u",
                "-m",
                "mlx_lm",
                "lora",
                "--config",
                str(prepared.DEST / f"config-{seed}.json"),
            ],
            plan["train_timeout"],
        ),
        (
            "infer",
            [sys.executable, "-m", __spec__.name, "infer", "--seed", str(seed)],
            plan["inference_timeout"],
        ),
    ]
    for name, command, timeout in commands:
        journal.append({"stage": name, "status": "started", "command": command})
        try:
            with (destination / f"{name}.log").open("x") as log:
                subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, timeout=timeout, check=True
                )
            journal.append({"stage": name, "status": "finished", "returncode": 0})
        except Exception as error:
            journal.append({"stage": name, "status": "failed", "error": repr(error)})
            raise
    path = destination / "predictions.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    completed = json.loads(Path(str(path) + ".run/completed.json").read_text())
    if completed != {"predictions": 180, "output_sha256": sha256_file(path)} or len(records) != 180:
        raise ValueError("incomplete predictions")
    starts = [(r["sample_id"], r["split"]) for r in records if r["status"] == "started"]
    ends = [r for r in records if r["status"] == "finished"]
    if starts != [(r["sample_id"], r["split"]) for r in ends]:
        raise ValueError("mismatched call records")
    reports = {
        s: classify(truth, [r for r in ends if r["split"] == s])
        for s, truth in truth_rows().items()
    }
    RunRecord._write(
        destination / "report.json",
        {
            "splits": reports,
            "gate_pass": gate(reports, plan["baselines"]),
            "seed": seed,
            "actual_model_calls": len(ends),
            "paid_api_calls": 0,
            "test_promoted": False,
            "predictions_sha256": sha256_file(path),
        },
    )
    journal.complete()
    print(json.dumps({s: r["correct"] for s, r in reports.items()}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run", "infer"])
    parser.add_argument("--seed", type=int, choices=prepared.SEEDS, default=prepared.SEEDS[0])
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    else:
        {"run": run, "infer": infer}[args.action](args.seed)
