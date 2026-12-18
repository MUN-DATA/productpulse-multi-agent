"""One frozen matched-update data intervention. No automatic tuning or promotion."""

import argparse
import json
import signal
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier import v3_relation_baseline as relation
from experiments.evidence_relation_classifier import v3_timeout_repair as repair

core = relation.core
ROOT = core.base.ROOT / "outputs/v3-relation-trial-20261123"
ARMS = ("control", "augmented")


def rows():
    result = []
    for entry in core.runtime():
        if entry["routing"]["route"] == "semantic":
            result.append(
                {
                    "split": "old_train" if entry["split"] == "train" else "old_dev",
                    "row": entry["row"],
                }
            )
    for probe in relation.probes():
        result.append({"split": "new_" + probe["family"], "row": probe["row"]})
    return result


def config(arm):
    if arm not in ARMS:
        raise ValueError("unknown arm")
    old = json.loads((core.ROOT / "config.json").read_text())
    return {
        **old,
        "data": str(ROOT / arm / "data"),
        "adapter_path": str(ROOT / arm / "adapter"),
        "save_every": 30,
    }


def prepare():
    core.validate()
    manifest = json.loads((relation.data.DEST / "manifest.json").read_text())
    for path, digest in manifest["hashes"].items():
        if core.sha256_file(Path(path)) != digest:
            raise ValueError("relation data drift")
    runtime = rows()
    if len(runtime) != 102 or len({r["row"]["sample_id"] for r in runtime}) != 102:
        raise ValueError("wrong evaluation count")
    truth = {r["sample_id"]: r["label"] for part in core.assets.truth_rows().values() for r in part}
    for line in (relation.data.DEST / "golden/train.jsonl").read_text().splitlines():
        r = json.loads(line)
        truth[r["sample_id"]] = r["label"]
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(core.base.MODEL), local_files_only=True)
    exports, lengths = {}, {}
    for arm in ARMS:
        accepted = {"old_train"} | ({"new_train"} if arm == "augmented" else set())
        exports[arm], lengths[arm] = [], []
        for entry in runtime:
            if entry["split"] not in accepted:
                continue
            r = entry["row"]
            messages = core.messages(r) + [
                {"role": "assistant", "content": json.dumps({"label": truth[r["sample_id"]]})}
            ]
            full = tokenizer.apply_chat_template(messages, return_dict=False)
            prefix = tokenizer.apply_chat_template(
                messages[:-1], return_dict=False, add_generation_prompt=True, enable_thinking=False
            )
            if len(full) > 512 or full[: len(prefix)] != prefix:
                raise ValueError("truncated or mismatched supervision")
            if messages[-1]["content"] not in tokenizer.decode(full[len(prefix) :]):
                raise ValueError("label missing from supervision")
            exports[arm].append({"messages": messages})
            lengths[arm].append(len(full))
    ROOT.mkdir(exist_ok=False)
    with (ROOT / "runtime.jsonl").open("x") as f:
        f.write("".join(json.dumps(r) + "\n" for r in runtime))
    paths = [Path(__file__), Path(relation.__file__), Path(repair.__file__), ROOT / "runtime.jsonl"]
    for arm in ARMS:
        directory = ROOT / arm
        (directory / "data").mkdir(parents=True)
        for split in ("train", "valid"):
            p = directory / "data" / f"{split}.jsonl"
            with p.open("x") as f:
                f.write("".join(json.dumps(r) + "\n" for r in exports[arm]))
            paths.append(p)
        core.RunRecord._write(directory / "config.json", config(arm))
        paths.append(directory / "config.json")
    source = json.loads((core.ROOT / "plan.json").read_text())
    core.RunRecord._write(
        ROOT / "plan.json",
        {
            "hashes": {
                **source["hashes"],
                **manifest["hashes"],
                **{str(p): core.sha256_file(p) for p in paths},
            },
            "model": source["model"],
            "environment": source["environment"],
            "seed": 20261120,
            "steps": 180,
            "batch_size": 3,
            "sample_slots_per_arm": 540,
            "train_counts": {a: len(exports[a]) for a in ARMS},
            "max_tokens": {a: max(lengths[a]) for a in ARMS},
            "sampling": "MLX native length-grouped shuffled batches, no class/family oversampling",
            "exposure": "control 12 dataset passes; augmented 7 full passes plus 57 sample slots",
            "rehearsal": "augmented pool old:new = 45:24, both pools class-balanced",
            "fairness": "Equal updates/slots; different tokens, FLOPs and old-data exposure",
            "validation": "train-copy loss monitoring only; final step selection",
            "train_timeout": 3600,
            "infer_timeout": 900,
            "new_generation_calls": 204,
            "gate": "old correctness/each recall >= control; new correctness>=10/12 and >control; "
            "new relation pairs>=3/4 and >control; order pairs>=5/6 and >control; "
            "new insufficient=4/4; all dev outputs valid",
            "on_failure": "Record both arms; engineering error stops; no retries or seed search",
            "scope": "Development data intervention only; no heldout run or deployment",
        },
    )


def validate():
    plan = json.loads((ROOT / "plan.json").read_text())
    for path, digest in plan["hashes"].items():
        if core.sha256_file(Path(path)) != digest:
            raise ValueError("frozen asset drift")
    if (
        core.environment() != plan["environment"]
        or core.asset_hashes(core.base.MODEL) != plan["model"]
    ):
        raise ValueError("model/environment drift")
    return plan


def infer(arm):
    plan = validate()
    repair.verify_final_weights(ROOT / arm)
    signal.alarm(plan["infer_timeout"])
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(str(core.base.MODEL), adapter_path=str(ROOT / arm / "adapter"))
    journal = core.RunRecord(
        ROOT / arm / "calls.jsonl",
        {
            "plan": core.sha256_file(ROOT / "plan.json"),
            "adapter": core.sha256_file(ROOT / arm / "adapter/adapters.safetensors"),
        },
    )
    entries = [json.loads(s) for s in (ROOT / "runtime.jsonl").read_text().splitlines()]
    for entry in entries:
        r = entry["row"]
        identity = {"sample_id": r["sample_id"], "split": entry["split"]}
        journal.append({"status": "started", **identity})
        prompt = tokenizer.apply_chat_template(
            core.messages(r), tokenize=False, add_generation_prompt=True, enable_thinking=False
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
                **identity,
                "raw_output": raw,
                "label": core.base.parse(raw),
                "input_tokens": len(tokenizer.encode(prompt)),
                "output_tokens_reencoded": len(tokenizer.encode(raw)),
            }
        )
    journal.complete()
    signal.alarm(0)


def score():
    validate()
    old = core.assets.truth_rows()
    truth = {"old_train": old["train"], "old_dev": old["old"] + old["new"]}
    ids = {r["row"]["sample_id"] for r in rows()}
    truth = {s: [r for r in records if r["sample_id"] in ids] for s, records in truth.items()}
    for split in ("train", "dev"):
        truth["new_" + split] = [
            json.loads(s)
            for s in (relation.data.DEST / "golden" / f"{split}.jsonl").read_text().splitlines()
        ]
    reports = {}
    for arm in ARMS:
        p = ROOT / arm / "calls.jsonl"
        marker = json.loads(Path(str(p) + ".run/completed.json").read_text())
        if marker != {"predictions": 204, "output_sha256": core.sha256_file(p)}:
            raise ValueError("incomplete predictions")
        records = [json.loads(s) for s in p.read_text().splitlines()]
        done = [r for r in records if r["status"] == "finished"]
        starts = [(r["sample_id"], r["split"]) for r in records if r["status"] == "started"]
        if len(set(starts)) != 102 or starts != [(r["sample_id"], r["split"]) for r in done]:
            raise ValueError("identity mismatch")
        reports[arm] = {
            s: (relation.metrics if s.startswith("new") else core.classify)(
                t, [r for r in done if r["split"] == s]
            )
            for s, t in truth.items()
        }
    control, candidate = reports["control"], reports["augmented"]
    o, n = candidate["old_dev"], candidate["new_dev"]
    gate = (
        o["valid"] == 21
        and n["valid"] == 12
        and o["correct"] >= control["old_dev"]["correct"]
        and all(
            o["per_class"][k]["recall"] >= control["old_dev"]["per_class"][k]["recall"]
            for k in core.base.LABELS
        )
        and n["correct"] >= 10
        and n["correct"] > control["new_dev"]["correct"]
        and n["relation_both_correct"] >= 3
        and n["relation_both_correct"] > control["new_dev"]["relation_both_correct"]
        and n["order_both_correct"] >= 5
        and n["order_both_correct"] > control["new_dev"]["order_both_correct"]
        and n["per_class"]["insufficient"]["recall"] == 1
    )
    core.RunRecord._write(
        ROOT / "report.json",
        {
            "arms": reports,
            "data_intervention_gate": gate,
            "generation_calls": 204,
            "paid_api_calls": 0,
            "automatic_promotion": False,
        },
    )


def run():
    plan = validate()
    journal = core.RunRecord(ROOT / "batch.jsonl", {"plan": core.sha256_file(ROOT / "plan.json")})
    for arm in ARMS:
        for stage in ("train", "infer"):
            command = (
                [
                    sys.executable,
                    "-u",
                    "-m",
                    "mlx_lm",
                    "lora",
                    "--config",
                    str(ROOT / arm / "config.json"),
                ]
                if stage == "train"
                else [sys.executable, "-m", __spec__.name, "infer", "--arm", arm]
            )
            journal.append({"arm": arm, "stage": stage, "status": "started"})
            try:
                validate()
                with (ROOT / arm / f"{stage}.log").open("x") as log:
                    subprocess.run(
                        command,
                        check=True,
                        timeout=plan[stage + "_timeout"],
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    )
                journal.append({"arm": arm, "stage": stage, "status": "finished"})
            except Exception as error:
                journal.append(
                    {"arm": arm, "stage": stage, "status": "failed", "error": repr(error)}
                )
                raise
    score()
    journal.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run", "infer", "score"))
    parser.add_argument("--arm", choices=ARMS)
    args = parser.parse_args()
    if args.action == "infer":
        if args.arm is None:
            parser.error("arm required")
        infer(args.arm)
    else:
        {"prepare": prepare, "run": run, "score": score}[args.action]()
