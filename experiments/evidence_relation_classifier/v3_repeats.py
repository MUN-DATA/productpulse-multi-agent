"""Two prespecified fresh-base repetitions; never overwrite the first candidate."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier import v3_semantic as core

SOURCE = core.ROOT
ROOT = core.base.ROOT / "outputs/v3-repeats-20261123"
SEEDS = (20261121, 20261122)
write = core.RunRecord._write


def configuration(seed):
    if seed not in SEEDS:
        raise ValueError("unplanned seed")
    original = json.loads((SOURCE / "config.json").read_text())
    return {**original, "seed": seed, "adapter_path": str(ROOT / str(seed) / "adapter")}


def prepare():
    core.validate()
    core.read_journal("baselines", 42)
    core.read_journal("lora", 66)
    original_report = json.loads((SOURCE / "report.json").read_text())
    if not original_report["candidate_gate"]:
        raise ValueError("first candidate failed")
    ROOT.mkdir(exist_ok=False)
    source_plan = json.loads((SOURCE / "plan.json").read_text())
    for seed in SEEDS:
        directory = ROOT / str(seed)
        directory.mkdir()
        write(directory / "config.json", configuration(seed))
        (directory / "runtime.jsonl").write_bytes((SOURCE / "runtime.jsonl").read_bytes())
        paths = [
            Path(__file__),
            directory / "config.json",
            directory / "runtime.jsonl",
            SOURCE / "report.json",
            SOURCE / "baselines.jsonl",
            SOURCE / "lora.jsonl",
        ]
        write(
            directory / "plan.json",
            {
                **source_plan,
                "hashes": {**source_plan["hashes"], **{str(p): core.sha256_file(p) for p in paths}},
                "max_model_calls": 66,
                "budget": "one fresh-base local seed, 180 updates, 66 generations",
                "seed": seed,
            },
        )
    write(
        ROOT / "protocol.json",
        {
            "seeds": [20261120, *SEEDS],
            "additional_model_calls": 132,
            "source_plan": core.sha256_file(SOURCE / "plan.json"),
            "plans": {str(s): core.sha256_file(ROOT / str(s) / "plan.json") for s in SEEDS},
            "selection": "Keep first candidate; report all seeds without best-seed search",
            "gate": "All three seeds must pass the original development gate",
            "quality_failure": "Finish both seeds; any gate failure blocks test promotion",
            "engineering_failure": "Stop batch, retain partial logs, no automatic retry",
            "heldout": "No held-out inference in this command",
        },
    )


def score_seed(seed):
    predictions = core.read_journal("lora", 66)
    lookup = {r["sample_id"]: r for rs in core.assets.truth_rows().values() for r in rs}
    partitions = {}
    for split in ("train", "dev"):
        p = [r for r in predictions if (r["split"] == "train") == (split == "train")]
        partitions[split] = core.classify([lookup[r["sample_id"]] for r in p], p)
    fit, dev = partitions["train"], partitions["dev"]
    few = json.loads((SOURCE / "report.json").read_text())["arms"]["few"]["semantic"]
    gate = (
        fit["correct"] >= 42
        and fit["valid"] == 45
        and dev["valid"] == 21
        and all(r["recall"] >= 0.75 for r in dev["per_class"].values())
        and dev["macro_f1"] >= few["macro_f1"]
        and dev["correct"] > few["correct"]
    )
    result = {
        "seed": seed,
        **partitions,
        "candidate_gate": gate,
        "new_model_calls": 66,
        "reused_baselines": str(SOURCE / "baselines.jsonl"),
        "paid_api_calls": 0,
        "adapter_sha256": core.sha256_file(core.ROOT / "adapter/adapters.safetensors"),
        "input_tokens": sum(p["input_tokens"] for p in predictions),
        "output_tokens_reencoded": sum(p["output_tokens_reencoded"] for p in predictions),
    }
    write(core.ROOT / "report.json", result)


def run_seed(seed):
    core.ROOT = ROOT / str(seed)
    plan = core.validate()
    journal = core.RunRecord(core.ROOT / "batch.jsonl", {"seed": seed})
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
                str(core.ROOT / "config.json"),
            ],
            plan["train_timeout"],
        ),
        (
            "infer",
            [sys.executable, "-m", __spec__.name, "infer", "--seed", str(seed)],
            plan["inference_timeout"],
        ),
    ]
    for stage, command, timeout in commands:
        journal.append({"stage": stage, "status": "started"})
        try:
            with (core.ROOT / f"{stage}.log").open("x") as log:
                subprocess.run(
                    command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=timeout
                )
            journal.append({"stage": stage, "status": "finished"})
        except Exception as error:
            journal.append({"stage": stage, "status": "failed", "error": repr(error)})
            raise
    score_seed(seed)
    journal.complete()


def run():
    protocol = json.loads((ROOT / "protocol.json").read_text())
    journal = core.RunRecord(
        ROOT / "batch.jsonl", {"protocol": core.sha256_file(ROOT / "protocol.json")}
    )
    for seed in SEEDS:
        if core.sha256_file(ROOT / str(seed) / "plan.json") != protocol["plans"][str(seed)]:
            raise ValueError("plan drift")
        journal.append({"seed": seed, "status": "started"})
        try:
            run_seed(seed)
        except Exception as error:
            journal.append({"seed": seed, "status": "failed", "error": repr(error)})
            raise
        journal.append({"seed": seed, "status": "finished"})
    first = json.loads((SOURCE / "report.json").read_text())
    reports = [
        {
            "seed": 20261120,
            "train": first["fit"],
            "dev": first["arms"]["lora"]["semantic"],
            "candidate_gate": first["candidate_gate"],
        }
    ]
    reports += [json.loads((ROOT / str(s) / "report.json").read_text()) for s in SEEDS]
    write(
        ROOT / "report.json",
        {
            "seeds": reports,
            "stability_gate": all(r["candidate_gate"] for r in reports),
            "new_model_calls": 132,
            "total_including_original": 240,
            "independent_dev_pairs": 21,
            "dev_predictions_across_seeds": 63,
            "heldout_executed": False,
            "paid_api_calls": 0,
        },
    )
    journal.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run", "infer"))
    parser.add_argument("--seed", type=int, choices=SEEDS)
    args = parser.parse_args()
    if args.action == "infer":
        if args.seed is None:
            parser.error("infer requires --seed")
        core.ROOT = ROOT / str(args.seed)
        core.infer("lora")
    else:
        {"prepare": prepare, "run": run}[args.action]()
