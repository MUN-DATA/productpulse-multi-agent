"""One bounded balanced-batch intervention, with automatic replay and no promotion."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier import balanced_batches, balanced_lora
from experiments.evidence_relation_classifier import v3_checkpoint_audit as audit
from experiments.evidence_relation_classifier import v3_relation_trial as prior

SOURCE = prior.ROOT
core = prior.core
ROOT = core.base.ROOT / "outputs/v3-balanced-trial-20261124"


def configuration():
    original = json.loads((SOURCE / "augmented/config.json").read_text())
    return {**original, "adapter_path": str(ROOT / "balanced/adapter")}


def prepare():
    prior.validate()
    ROOT.mkdir(exist_ok=False)
    (ROOT / "balanced").mkdir()
    core.RunRecord._write(ROOT / "balanced/config.json", configuration())
    (ROOT / "runtime.jsonl").write_bytes((SOURCE / "runtime.jsonl").read_bytes())
    paths = [
        Path(__file__),
        Path(balanced_batches.__file__),
        Path(balanced_lora.__file__),
        Path(prior.__file__),
        Path(core.__file__),
        Path(core.base.__file__),
        Path(prior.relation.__file__),
        Path(prior.repair.__file__),
        Path(audit.__file__),
        ROOT / "runtime.jsonl",
        ROOT / "balanced/config.json",
        SOURCE / "augmented/config.json",
        SOURCE / "augmented/data/train.jsonl",
        SOURCE / "augmented/data/valid.jsonl",
        SOURCE / "augmented/calls.jsonl",
        SOURCE / "report.json",
    ]
    old = core.assets.truth_rows()
    ids = {r["row"]["sample_id"] for r in prior.rows()}
    truth = {
        "old_train": [r for r in old["train"] if r["sample_id"] in ids],
        "old_dev": [r for r in old["old"] + old["new"] if r["sample_id"] in ids],
    }
    for split in ("train", "dev"):
        truth["new_" + split] = [
            json.loads(s)
            for s in (prior.relation.data.DEST / "golden" / f"{split}.jsonl")
            .read_text()
            .splitlines()
        ]
    core.RunRecord._write(ROOT / "truth.json", truth)
    paths.append(ROOT / "truth.json")
    core.RunRecord._write(
        ROOT / "plan.json",
        {
            "hashes": {str(p): core.sha256_file(p) for p in paths},
            "model": core.asset_hashes(core.base.MODEL),
            "environment": core.environment(),
            "train_timeout": 3600,
            "infer_timeout": 900,
            "new_calls": 102,
            "training_steps": 180,
            "control": "Existing augmented final180: same 69 rows, model, seed and hyperparameters",
            "changed": "Balanced batches change ordering, padding and partial-epoch exposure",
            "gate": "old21/21 new>=11/12 relation>=3/4 order>=5/6 insufficient4/4; train>=66/69",
            "no_heldout": True,
            "no_retry": True,
            "no_promotion": True,
        },
    )


def validate():
    plan = json.loads((ROOT / "plan.json").read_text())
    for p, digest in plan["hashes"].items():
        if core.sha256_file(Path(p)) != digest:
            raise ValueError("frozen asset drift")
    if (
        core.asset_hashes(core.base.MODEL) != plan["model"]
        or core.environment() != plan["environment"]
    ):
        raise ValueError("model/environment drift")
    return plan


def verify_exposure():
    path = ROOT / "balanced/balanced-exposure.jsonl"
    marker = json.loads(Path(str(path) + ".run/completed.json").read_text())
    rows = [json.loads(s) for s in path.read_text().splitlines()]
    if marker != {"predictions": 180, "output_sha256": core.sha256_file(path)} or len(rows) != 180:
        raise ValueError("incomplete exposure ledger")
    labels = [
        balanced_batches.label_of(json.loads(s))
        for s in Path(configuration()["data"]).joinpath("train.jsonl").read_text().splitlines()
    ]
    expected = [
        (epoch, b, i)
        for epoch in range(8)
        for b, i in enumerate(balanced_batches.epoch_indices(labels, 20261120, epoch))
    ][:180]
    for row, (epoch, batch, indices) in zip(rows, expected):
        if (row["epoch"], row["batch"], row["indices"]) != (epoch, batch, indices):
            raise ValueError("sampling drift")
        if set(row["labels"]) != set(balanced_batches.LABELS):
            raise ValueError("unbalanced batch")
    prior.repair.verify_final_weights(ROOT / "balanced")


def infer():
    validate()
    verify_exposure()
    prior.ROOT = ROOT
    prior.validate = validate
    prior.infer("balanced")


def score():
    validate()
    verify_exposure()
    path = ROOT / "balanced/calls.jsonl"
    marker = json.loads(Path(str(path) + ".run/completed.json").read_text())
    if marker != {"predictions": 204, "output_sha256": core.sha256_file(path)}:
        raise ValueError("incomplete replay")
    logs = [json.loads(s) for s in path.read_text().splitlines()]
    done = [r for r in logs if r["status"] == "finished"]
    expected = [(r["row"]["sample_id"], r["split"]) for r in prior.rows()]
    if [(r["sample_id"], r["split"]) for r in done] != expected:
        raise ValueError("prediction identity mismatch")
    truth = json.loads((ROOT / "truth.json").read_text())
    results = {
        s: (prior.relation.metrics if s.startswith("new") else core.classify)(
            t, [r for r in done if r["split"] == s]
        )
        for s, t in truth.items()
    }
    passed = (
        audit.eligible(results["old_dev"], results["new_dev"])
        and results["old_train"]["correct"] + results["new_train"]["correct"] >= 66
        and results["old_train"]["valid"] + results["new_train"]["valid"] == 69
    )
    core.RunRecord._write(
        ROOT / "report.json",
        {
            "results": results,
            "candidate_gate": passed,
            "training_runs": 1,
            "generation_calls": 102,
            "paid_api_calls": 0,
            "independent_test": False,
            "automatic_promotion": False,
        },
    )
    print(
        json.dumps({"correct": {s: r["correct"] for s, r in results.items()}, "gate": passed}),
        flush=True,
    )


def run():
    plan = validate()
    journal = core.RunRecord(ROOT / "batch.jsonl", {"plan": core.sha256_file(ROOT / "plan.json")})
    commands = [
        (
            "train",
            [
                sys.executable,
                "-u",
                "-m",
                balanced_lora.__name__,
                "--config",
                str(ROOT / "balanced/config.json"),
            ],
        ),
        ("infer", [sys.executable, "-u", "-m", __spec__.name, "infer"]),
    ]
    for stage, command in commands:
        journal.append({"stage": stage, "status": "started"})
        try:
            validate()
            with (ROOT / "balanced" / f"{stage}.log").open("x") as log:
                subprocess.run(
                    command,
                    check=True,
                    timeout=plan[stage + "_timeout"],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            journal.append({"stage": stage, "status": "finished"})
        except Exception as exc:
            journal.append({"stage": stage, "status": "failed", "error_type": type(exc).__name__})
            raise
    score()
    journal.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run", "infer", "score"))
    globals()[parser.parse_args().action]()
