"""One predeclared relation-expression intervention; reuse preserved control, no search."""
# ruff: noqa: E501 -- authored contrast sentences retained on readable lines

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier import v2_expanded_batch as batch
from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

ROOT = batch.base.ROOT / "outputs/v2-relation-trial-20261121"
CONTROL = batch.ROOT
SEED = 20261120
ORIGINAL_ROWS = batch.runtime_rows
REWRITES = {
    "PP-FT2-D-F05-P1": "For q8, authorization starts at sequence position 5; reservation finishes at "
    "position 4. The single sequence ledger therefore places reservation before authorization.",
    "PP-FT2-D-F05-P2": "For q8, authorization starts at sequence position 4; reservation finishes at "
    "position 5. The single sequence ledger therefore places reservation after authorization.",
    "PP-FT2-D-F05-P3": "For q8 both reservation-finished and authorization-started are recorded. "
    "Neither timestamps nor sequence positions survive, so their order is not established.",
    "PP-FT2-E-F06-P1": "Throughout the entire target window the authoritative uninterrupted history "
    "shows active mode. Active and maintenance are mutually exclusive, so maintenance never occurs.",
    "PP-FT2-E-F06-P2": "There is a verified maintenance-mode transition for the target route inside "
    "the window. Other instants are unrecorded; the observed transition still establishes an occurrence.",
    "PP-FT2-E-F06-P3": "Only the starting and ending states are recorded as active. Intervening "
    "transitions are unrecorded, so the two snapshots do not establish the full interval's state.",
    "PP-FT2-E-F07-P1": "Request k7 succeeded on attempt 1 according to the attempt ledger. "
    "No retry was required, so no attempt 2 exists.",
    "PP-FT2-E-F07-P2": "Request k7 succeeded on attempt 2 after attempt 1 failed. "
    "The attempt ledger distinguishes the successful retry from the failed initial attempt.",
    "PP-FT2-E-F07-P3": "The final summary records eventual success for k7. Attempt-level records "
    "were discarded, so that success cannot be attributed to the first attempt.",
    "PP-FT2-E-F09-P1": "For job J, the trusted sequencer places notification after completion. "
    "Wall-clock values are absent, but the single sequencer establishes this order.",
    "PP-FT2-E-F09-P2": "For job J, the trusted sequencer places notification before completion. "
    "Wall-clock values are absent, but the single sequencer establishes this order.",
    "PP-FT2-E-F09-P3": "For job J, completion and notification appear in separate logs. "
    "Neither timestamps nor a cross-log sequence exists; their order remains unresolved.",
}


def treatment_rows():
    rows = copy.deepcopy(ORIGINAL_ROWS())
    changed = []
    for split, row in rows:
        if row["sample_id"] in REWRITES:
            if split != "train":
                raise ValueError("attempt to alter development input")
            changed.append(row["sample_id"])
            row["evidence"]["text"] = REWRITES[row["sample_id"]]
    if set(changed) != set(REWRITES):
        raise ValueError("missing rewrite ancestry")
    return rows


def prepare():
    control_plan = batch.validate()
    control_report = CONTROL / str(SEED) / "report.json"
    if not control_report.exists():
        raise ValueError("preserved control unavailable")
    originals = {r["sample_id"]: r for s, r in ORIGINAL_ROWS() if s == "train"}
    truth = {r["sample_id"]: r["label"] for r in batch.truth_rows()["train"]}
    rows = [r for s, r in treatment_rows() if s == "train"]
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(batch.base.MODEL), local_files_only=True)
    exports, ancestry = [], []
    for row in rows:
        messages = batch.base.messages(row) + [
            {"role": "assistant", "content": json.dumps({"label": truth[row["sample_id"]]})}
        ]
        full = tokenizer.apply_chat_template(messages, return_dict=False)
        prefix = tokenizer.apply_chat_template(
            messages[:-1], add_generation_prompt=True, enable_thinking=False, return_dict=False
        )
        if len(full) > 512 or full[: len(prefix)] != prefix:
            raise ValueError("template/truncation failure")
        exports.append({"messages": messages})
        if row["sample_id"] in REWRITES:
            ancestry.append(
                {
                    "sample_id": row["sample_id"],
                    "label": truth[row["sample_id"]],
                    "before": originals[row["sample_id"]]["evidence"]["text"],
                    "after": row["evidence"]["text"],
                    "review": "author nonblind: same facts with explicit derived relation",
                }
            )
    ROOT.mkdir(exist_ok=False, parents=True)
    (ROOT / "data").mkdir()
    for split in ("train", "valid"):
        with (ROOT / "data" / f"{split}.jsonl").open("x") as handle:
            handle.write("".join(json.dumps(r) + "\n" for r in exports))
    old_config = json.loads((batch.prepared.DEST / f"config-{SEED}.json").read_text())
    config = {
        **old_config,
        "data": str(ROOT / "data"),
        "adapter_path": str(ROOT / f"adapter-{SEED}"),
    }
    RunRecord._write(ROOT / f"config-{SEED}.json", config)
    RunRecord._write(ROOT / "ancestry.json", ancestry)
    paths = [
        Path(__file__),
        Path(batch.__file__),
        control_report,
        ROOT / "ancestry.json",
        ROOT / f"config-{SEED}.json",
        ROOT / "data/train.jsonl",
        ROOT / "data/valid.jsonl",
    ]
    plan = copy.deepcopy(control_plan)
    plan["hashes"].update({str(p): sha256_file(p) for p in paths})
    plan["intervention"] = {
        "changed_pairs": 12,
        "families": 4,
        "train_pairs": 60,
        "seeds": [SEED],
        "control": str(control_report),
        "reuse_control": True,
        "limits": "Explicit relational phrasing, not mere reordering; token lengths/padding differ",
        "acceptance": "Existing gate plus both new regressions fixed and new-dev >= control 18/18",
        "stop": "One treatment only. No auto-retry, seed search, or test promotion",
    }
    RunRecord._write(ROOT / "plan.json", plan)


def install():
    batch.ROOT = ROOT
    batch.prepared.DEST = ROOT
    batch.runtime_rows = treatment_rows


def infer():
    install()
    batch.infer(SEED)


def run():
    install()
    plan = batch.validate()
    destination = ROOT / str(SEED)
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
                str(ROOT / f"config-{SEED}.json"),
            ],
            plan["train_timeout"],
        ),
        ("infer", [sys.executable, "-m", __spec__.name, "infer"], plan["inference_timeout"]),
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
    score()
    journal.complete()


def score():
    path = ROOT / str(SEED) / "predictions.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    complete = json.loads(Path(str(path) + ".run/completed.json").read_text())
    if complete != {"predictions": 180, "output_sha256": sha256_file(path)}:
        raise ValueError("incomplete replay")
    ends = [r for r in records if r["status"] == "finished"]
    starts = [(r["sample_id"], r["split"]) for r in records if r["status"] == "started"]
    if len(records) != 180 or starts != [(r["sample_id"], r["split"]) for r in ends]:
        raise ValueError("call mismatch")
    reports = {
        s: batch.classify(truth, [r for r in ends if r["split"] == s])
        for s, truth in batch.truth_rows().items()
    }
    regression_ids = {"PP-FT2-D-F09-P2", "PP-FT2-D-F10-P2"}
    fixed = all(r["label"] == "refuted" for r in ends if r["sample_id"] in regression_ids)
    plan = json.loads((ROOT / "plan.json").read_text())
    accepted = batch.gate(reports, plan["baselines"]) and fixed and reports["new"]["correct"] == 18
    RunRecord._write(
        ROOT / str(SEED) / "report.json",
        {
            "splits": reports,
            "gate_pass": accepted,
            "regressions_fixed": fixed,
            "actual_model_calls": len(ends),
            "test_promoted": False,
            "paid_api_calls": 0,
            "train_replay_note": "treatment wording, not control's original training wording",
        },
    )
    print(
        json.dumps(
            {"accepted": accepted, "correct": {s: r["correct"] for s, r in reports.items()}}
        ),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run", "infer"])
    args = parser.parse_args()
    {"prepare": prepare, "run": run, "infer": infer}[args.action]()
