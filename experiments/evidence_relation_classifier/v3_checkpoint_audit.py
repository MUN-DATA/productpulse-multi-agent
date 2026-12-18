"""Development checkpoint trajectory, never a heldout re-score or training retry."""

import argparse
import gc
import json
import shutil
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier import v3_relation_trial as trial

core = trial.core
DEST = core.base.ROOT / "outputs/v3-checkpoint-audit-20261124"
STEPS = (30, 60, 90, 120, 150, 180)


def eligible(old, new):
    return (
        old["correct"] == 21
        and old["valid"] == 21
        and new["valid"] == 12
        and new["correct"] >= 11
        and new["relation_both_correct"] >= 3
        and new["order_both_correct"] >= 5
        and new["per_class"]["insufficient"]["recall"] == 1
    )


def prepare():
    trial.validate()
    rows = [r for r in trial.rows() if r["split"] in ("old_dev", "new_dev")]
    assert len(rows) == 33
    DEST.mkdir(exist_ok=False)
    core.RunRecord._write(DEST / "runtime.json", rows)
    old = core.assets.truth_rows()
    ids = {r["row"]["sample_id"] for r in rows}
    truth = {
        "old_dev": [r for r in old["old"] + old["new"] if r["sample_id"] in ids],
        "new_dev": [
            json.loads(s)
            for s in (trial.relation.data.DEST / "golden/dev.jsonl").read_text().splitlines()
        ],
    }
    core.RunRecord._write(DEST / "truth.json", truth)
    paths = [
        Path(__file__),
        DEST / "runtime.json",
        DEST / "truth.json",
        Path(core.__file__),
        Path(core.base.__file__),
    ]
    for step in STEPS:
        directory = DEST / str(step)
        directory.mkdir()
        source = trial.ROOT / "augmented/adapter"
        shutil.copyfile(
            source / f"{step:07d}_adapters.safetensors", directory / "adapters.safetensors"
        )
        shutil.copyfile(source / "adapter_config.json", directory / "adapter_config.json")
        paths.extend([directory / "adapters.safetensors", directory / "adapter_config.json"])
    core.RunRecord._write(
        DEST / "plan.json",
        {
            "hashes": {str(p): core.sha256_file(p) for p in paths},
            "model": core.asset_hashes(core.base.MODEL),
            "steps": list(STEPS),
            "environment": core.environment(),
            "max_calls": 198,
            "timeout_seconds": 900,
            "messages": core.digest_json([core.messages(r["row"]) for r in rows]),
            "gate": "old21/21; new>=11/12; relation>=3/4; order>=5/6; insufficient4/4; all valid",
            "selection": "earliest passing step, or none; development candidate only",
            "no_training": True,
            "no_heldout": True,
        },
    )


def validate():
    plan = json.loads((DEST / "plan.json").read_text())
    for name, digest in plan["hashes"].items():
        if core.sha256_file(Path(name)) != digest:
            raise ValueError("frozen input drift")
    if core.asset_hashes(core.base.MODEL) != plan["model"]:
        raise ValueError("base model drift")
    return plan


def worker():
    validate()
    rows = json.loads((DEST / "runtime.json").read_text())
    import mlx.core as mx
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    journal = core.RunRecord(DEST / "calls.jsonl", {"plan": core.sha256_file(DEST / "plan.json")})
    for step in STEPS:
        model, tokenizer = load(str(core.base.MODEL), adapter_path=str(DEST / str(step)))
        for entry in rows:
            row = entry["row"]
            identity = dict(step=step, split=entry["split"], sample_id=row["sample_id"])
            journal.append({"status": "started", **identity})
            prompt = tokenizer.apply_chat_template(
                core.messages(row),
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
                {"status": "finished", **identity, "raw_output": raw, "label": core.base.parse(raw)}
            )
        model = tokenizer = None
        gc.collect()
        mx.clear_cache()
    journal.complete()


def score():
    validate()
    path = DEST / "calls.jsonl"
    complete = json.loads((DEST / "calls.jsonl.run/completed.json").read_text())
    records = [json.loads(s) for s in path.read_text().splitlines()]
    if complete != {"predictions": 396, "output_sha256": core.sha256_file(path)}:
        raise ValueError("incomplete output")
    done = [r for r in records if r["status"] == "finished"]

    def keys(r):
        return (r["step"], r["sample_id"], r["split"])

    if len(done) != 198 or len({keys(r) for r in done}) != 198:
        raise ValueError("duplicate or missing predictions")
    if [keys(r) for r in records if r["status"] == "started"] != [keys(r) for r in done]:
        raise ValueError("call identity mismatch")
    truth = json.loads((DEST / "truth.json").read_text())
    results = {}
    for step in STEPS:
        old = core.classify(
            truth["old_dev"], [r for r in done if r["step"] == step and r["split"] == "old_dev"]
        )
        new = trial.relation.metrics(
            truth["new_dev"], [r for r in done if r["step"] == step and r["split"] == "new_dev"]
        )
        results[str(step)] = dict(old=old, new=new, eligible=eligible(old, new))
    candidate = next((s for s in STEPS if results[str(s)]["eligible"]), None)
    prior = [json.loads(s) for s in (trial.ROOT / "augmented/calls.jsonl").read_text().splitlines()]
    prior = {r["sample_id"]: r["label"] for r in prior if r["status"] == "finished"}
    mismatch = [
        r["sample_id"] for r in done if r["step"] == 180 and r["label"] != prior[r["sample_id"]]
    ]
    core.RunRecord._write(
        DEST / "report.json",
        dict(
            results=results,
            candidate_step=candidate,
            final_step_replay_mismatches=mismatch,
            generation_calls=198,
            training_runs=0,
            independent_test=False,
        ),
    )
    print(
        json.dumps(
            {
                s: {
                    "old": v["old"]["correct"],
                    "new": v["new"]["correct"],
                    "relations": v["new"]["relation_both_correct"],
                    "eligible": v["eligible"],
                }
                for s, v in results.items()
            },
            indent=2,
        )
    )
    print("Candidate", candidate, "Final replay mismatches", mismatch)


def run():
    validate()
    with (DEST / "worker.log").open("x") as log:
        try:
            subprocess.run(
                [sys.executable, "-m", __spec__.name, "worker"],
                check=True,
                timeout=900,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        except Exception as exc:
            core.RunRecord._write(DEST / "failure.json", {"type": type(exc).__name__})
            raise
    score()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "worker", "run", "score"))
    globals()[parser.parse_args().action]()
