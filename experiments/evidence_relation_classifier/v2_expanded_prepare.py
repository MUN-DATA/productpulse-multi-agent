"""Prepare reviewed development exports/configs only; never launches training."""

import json
from collections import Counter
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

DEST = base.ROOT / "outputs/v2-expanded-training-plan-20261121"
SEEDS = (20261120, 20261121, 20261122)


def export_rows():
    result, provenance = [], []
    for data in (base.DATA, base.ROOT / "v2_expanded"):
        truth = {
            r["sample_id"]: r
            for r in map(json.loads, (data / "golden/train.jsonl").read_text().splitlines())
        }
        for row in map(json.loads, (data / "runtime/train.jsonl").read_text().splitlines()):
            label = truth[row["sample_id"]]["label"]
            result.append(
                {
                    "messages": base.messages(row)
                    + [{"role": "assistant", "content": json.dumps({"label": label})}]
                }
            )
            provenance.append(
                {
                    "sample_id": row["sample_id"],
                    "label": label,
                    "source": str(data.relative_to(base.ROOT)),
                }
            )
    if len(result) != 60 or len({r["sample_id"] for r in provenance}) != 60:
        raise ValueError("count/identity drift")
    if Counter(r["label"] for r in provenance) != dict.fromkeys(base.LABELS, 20):
        raise ValueError("class balance drift")
    return result, provenance


def prepare():
    from transformers import AutoTokenizer

    rows, provenance = export_rows()
    tokenizer = AutoTokenizer.from_pretrained(str(base.MODEL), local_files_only=True)
    lengths = []
    for row in rows:
        messages = row["messages"]
        full = tokenizer.apply_chat_template(messages, return_dict=False)
        prefix = tokenizer.apply_chat_template(
            messages[:-1], add_generation_prompt=True, enable_thinking=False, return_dict=False
        )
        if len(full) > 512 or full[: len(prefix)] != prefix:
            raise ValueError("truncation/template mismatch")
        if messages[-1]["content"] not in tokenizer.decode(full[len(prefix) :]):
            raise ValueError("supervision missing")
        lengths.append(len(full))
    DEST.mkdir(exist_ok=False, parents=True)
    (DEST / "data").mkdir()
    for split in ("train", "valid"):
        with (DEST / "data" / f"{split}.jsonl").open("x") as handle:
            handle.write("".join(json.dumps(r) + "\n" for r in rows))
    RunRecord._write(DEST / "provenance.json", provenance)
    old = json.loads((base.ROOT / "outputs/v2-training-fit-20261120/config.json").read_text())
    for seed in SEEDS:
        config = {
            **old,
            "data": str(DEST / "data"),
            "iters": 180,
            "seed": seed,
            "adapter_path": str(DEST / f"adapter-{seed}"),
            "steps_per_eval": 180,
            "save_every": 180,
        }
        RunRecord._write(DEST / f"config-{seed}.json", config)
    sources = [Path(__file__), Path(base.__file__)]
    for directory in (base.DATA, base.ROOT / "v2_expanded"):
        sources.extend(directory / name / "train.jsonl" for name in ("runtime", "golden"))
    sources.extend(p for p in DEST.rglob("*.json*") if p.is_file())
    RunRecord._write(
        DEST / "plan.json",
        {
            "status": "Prepared only; no training run",
            "seeds": SEEDS,
            "train_pairs": 60,
            "train_families": 20,
            "max_length": max(lengths),
            "min_length": min(lengths),
            "template_checks": 60,
            "source_hashes": {str(p): sha256_file(p) for p in sources},
            "model": asset_hashes(base.MODEL),
            "environment": environment(),
            "validation_warning": "valid is train replay only; new18 and regression12 scored separately",
            "updates_per_seed": 180,
            "epochs": 12,
            "execution_required": "Before launch freeze bounded runner, scorer, baselines and rule coverage",
            "proposed_training_timeout_seconds_per_seed": 1800,
            "estimated_training_minutes_total": [60, 90],
            "estimate_basis": "Previous 72-step run roughly 6-9 seconds/update; not a completion promise",
            "paid_api_calls": 0,
        },
    )
    print(
        json.dumps(
            {
                "train_pairs": 60,
                "seeds_prepared": SEEDS,
                "max_tokens": max(lengths),
                "trained": False,
            }
        )
    )


if __name__ == "__main__":
    prepare()
