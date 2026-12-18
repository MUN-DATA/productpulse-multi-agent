"""Explicit new attempt after timeout; preserve every previously frozen asset."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier import v3_holdout as holdout
from experiments.evidence_relation_classifier import v3_repeats as repeats

core = repeats.core
FAILED = repeats.ROOT
ROOT = core.base.ROOT / "outputs/v3-repeats-timeout-repair-20261123"
TRAIN_TIMEOUT = 3600
SAVE_EVERY = 30


def configuration(seed):
    if seed not in repeats.SEEDS:
        raise ValueError("unplanned seed")
    original = json.loads((repeats.SOURCE / "config.json").read_text())
    return {
        **original,
        "seed": seed,
        "save_every": SAVE_EVERY,
        "adapter_path": str(ROOT / str(seed) / "adapter"),
    }


def prepare():
    core.validate()
    core.read_journal("baselines", 42)
    core.read_journal("lora", 66)
    if not json.loads((repeats.SOURCE / "report.json").read_text())["candidate_gate"]:
        raise ValueError("original candidate gate failed")
    failed = json.loads((FAILED / "followup_report.json").read_text())
    if failed["status"] != "engineering_failed" or failed["heldout_executed"]:
        raise ValueError("unexpected previous attempt state")
    ROOT.mkdir(exist_ok=False)
    source_plan = json.loads((repeats.SOURCE / "plan.json").read_text())
    frozen = [
        Path(__file__),
        Path(repeats.__file__),
        FAILED / "batch.jsonl",
        FAILED / "followup_report.json",
        repeats.SOURCE / "report.json",
        holdout.DATA / "manifest.json",
    ]
    for seed in repeats.SEEDS:
        directory = ROOT / str(seed)
        directory.mkdir()
        repeats.write(directory / "config.json", configuration(seed))
        (directory / "runtime.jsonl").write_bytes((repeats.SOURCE / "runtime.jsonl").read_bytes())
        paths = frozen + [directory / "config.json", directory / "runtime.jsonl"]
        repeats.write(
            directory / "plan.json",
            {
                **source_plan,
                "hashes": {**source_plan["hashes"], **{str(p): core.sha256_file(p) for p in paths}},
                "train_timeout": TRAIN_TIMEOUT,
                "max_model_calls": 66,
                "seed": seed,
                "budget": "one fresh-base 180-step attempt, 3600s training, 600s inference",
                "checkpoint": "weights every 30 steps; no optimizer/RNG resume claim",
            },
        )
    repeats.write(
        ROOT / "protocol.json",
        {
            "seeds": [20261120, *repeats.SEEDS],
            "additional_model_calls": 132,
            "plans": {str(s): core.sha256_file(ROOT / str(s) / "plan.json") for s in repeats.SEEDS},
            "failed_attempt": str(FAILED),
            "training_timeout": TRAIN_TIMEOUT,
            "save_every": SAVE_EVERY,
            "training_semantics_changed": False,
            "selection": "Same nominated seed; evaluate final 180-step weights only",
            "automatic_training_retry": False,
            "paid_api_calls": 0,
            "heldout_manifest_sha256": core.sha256_file(holdout.DATA / "manifest.json"),
        },
    )


def run_seed(seed):
    core.ROOT = ROOT / str(seed)
    plan = core.validate()
    journal = core.RunRecord(core.ROOT / "batch.jsonl", {"seed": seed, "repair": True})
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
        journal.append({"stage": stage, "status": "started", "timeout_seconds": timeout})
        try:
            if stage == "infer":
                verify_final_weights(core.ROOT)
            with (core.ROOT / f"{stage}.log").open("x") as log:
                subprocess.run(
                    command, check=True, timeout=timeout, stdout=log, stderr=subprocess.STDOUT
                )
            journal.append({"stage": stage, "status": "finished"})
        except Exception as error:
            journal.append({"stage": stage, "status": "failed", "error": repr(error)})
            raise
    repeats.score_seed(seed)
    journal.complete()


def verify_final_weights(directory):
    adapter = directory / "adapter"
    final = adapter / "0000180_adapters.safetensors"
    if not final.is_file() or not (adapter / "adapters.safetensors").is_file():
        raise ValueError(
            "complete 180-step weights required; intermediate weights cannot be scored"
        )
    if core.sha256_file(final) != core.sha256_file(adapter / "adapters.safetensors"):
        raise ValueError("final weight mismatch")


def activate():
    repeats.ROOT = ROOT
    repeats.run_seed = run_seed


def run():
    activate()
    journal = core.RunRecord(
        ROOT / "pipeline.jsonl",
        {
            "protocol": core.sha256_file(ROOT / "protocol.json"),
            "automatic_training_retry": False,
        },
    )
    try:
        journal.append({"stage": "repeats", "status": "started"})
        repeats.run()
        journal.append({"stage": "repeats", "status": "finished"})
        report = json.loads((ROOT / "report.json").read_text())
        if not report["stability_gate"]:
            repeats.write(
                ROOT / "followup_report.json",
                {
                    "status": "quality_failed",
                    "heldout_executed": False,
                },
            )
            journal.complete()
            return
        journal.append({"stage": "heldout", "status": "started"})
        with (ROOT / "heldout.log").open("x") as log:
            subprocess.run(
                [sys.executable, "-m", __spec__.name, "heldout"],
                check=True,
                timeout=960,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        result = json.loads((holdout.OUT / "report.json").read_text())
        repeats.write(
            ROOT / "followup_report.json",
            {
                "status": "completed",
                "heldout_executed": True,
                "holdout_gate": result["holdout_gate"],
                "paid_api_calls": 0,
                "heldout_report_sha256": core.sha256_file(holdout.OUT / "report.json"),
            },
        )
        journal.append({"stage": "heldout", "status": "finished"})
        journal.complete()
    except Exception as error:
        journal.append({"status": "failed", "error": repr(error)})
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run", "infer", "heldout"))
    parser.add_argument("--seed", type=int, choices=repeats.SEEDS)
    args = parser.parse_args()
    if args.action == "infer":
        if args.seed is None:
            parser.error("seed required")
        core.ROOT = ROOT / str(args.seed)
        verify_final_weights(core.ROOT)
        core.infer("lora")
    elif args.action == "heldout":
        activate()
        holdout.run()
    else:
        {"prepare": prepare, "run": run}[args.action]()
