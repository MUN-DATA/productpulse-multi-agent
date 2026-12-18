"""One bounded, predeclared development diagnostic. No training or held-out reads."""

import argparse
import gc
import json
import signal
import time
from collections import defaultdict
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.metrics import classification_report
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    digest_json,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    experiment_root,
    load_jsonl,
    model_input,
    sha256_file,
)

ROOT = experiment_root()
DEST = ROOT / "outputs/final-inference-diagnostic-20261120"
MODEL = ".model-cache/qwen3-1.7b-mlx-4bit"
ADAPTER = ROOT / "outputs/relation-diversity-pair-20261120/adapter-control"
DEFINITIONS = (
    "/no_think\nClassify one evidence item relative to the specific hypothesis. "
    "Use these definitions in order. irrelevant: a different feature/outcome/dependency or "
    "a non-overlapping time window. scope_gap: relevant evidence lacks the target platform, "
    "region or cohort coverage; an aggregate cannot establish the target segment result. "
    "For relevant, target-covered evidence: support means evidence favors the claimed mechanism "
    "or outcome; contradict means evidence weakens that specific claim, not absolute disproof. "
    "A failure inside the claimed mechanism favors it. A failure in an earlier dependency that "
    "prevents the claimed mechanism from executing weakens it, even though both describe failure. "
    "Target metric stability weakens a claimed decline. Recovery after rollback favors the "
    "rollout hypothesis; no recovery after rollback weakens it, without proving causality. "
    "Do not classify by positive/negative sentiment or timing alone. "
)
TASKS = {
    "flat": 'Return exactly {"label": "support|contradict|scope_gap|irrelevant"}, '
            "choosing one of the four labels, no explanation.",
    "route": 'Return exactly {"label": "in_scope|scope_gap|irrelevant"}, choosing one label. '
             "in_scope means relevant and covering the target; defer polarity to the next step.",
    "polarity": 'Coverage routing returned in_scope. Return {"label": "support|contradict"}, '
                "choosing one label by the above definitions, no explanation.",
}
ALLOWED = {"flat": {"support", "contradict", "scope_gap", "irrelevant"},
           "route": {"in_scope", "scope_gap", "irrelevant"},
           "polarity": {"support", "contradict"}}


def select_rows():
    selected = []
    for split, path in (("dev", ROOT / "data/dev.jsonl"),
                        ("hard_dev", ROOT / "data_v2/hard_dev.jsonl")):
        groups = defaultdict(list)
        for row in load_jsonl(path):
            groups[row["rationale_code"]].append(row)
        for key in sorted(groups):
            rows = sorted(groups[key], key=lambda r: r["sample_id"])
            for row in (rows[0], rows[-1]):
                selected.append({**row, "audit_split": split})
    if len(selected) != 40 or len({r["sample_id"] for r in selected}) != 40:
        raise ValueError("unexpected diagnostic sample")
    return selected


def messages(row, stage):
    payload = model_input(row)
    payload["evidence"].pop("limitations")
    payload["allowed_labels"] = sorted(ALLOWED[stage])
    return [{"role": "system", "content": DEFINITIONS + TASKS[stage]},
            {"role": "user", "content": json.dumps(payload, sort_keys=True)}]


def parse(text, stage):
    try:
        value = json.loads(text.strip())
        if isinstance(value, dict) and set(value) == {"label"}:
            label = value["label"]
            if isinstance(label, str) and label in ALLOWED[stage]:
                return label, True
    except json.JSONDecodeError:
        pass
    return "abstain", False


def prepare():
    if DEST.exists():
        raise ValueError("experiment already reserved")
    rows = select_rows()
    plan = {
        "selection": "first/last sample ID per rationale per dev split; no error-based selection",
        "sample_ids": [r["sample_id"] for r in rows], "samples": 40,
        "adapter_selection": "latest matched control, fixed beforehand; no adapter search",
        "source_hashes": {str(p): sha256_file(p) for p in
                          [ROOT / "data/dev.jsonl", ROOT / "data_v2/hard_dev.jsonl"]},
        "code_sha256": sha256_file(Path(__file__)),
        "model_assets": asset_hashes(MODEL), "adapter_assets": asset_hashes(ADAPTER),
        "environment": environment(), "definitions": DEFINITIONS, "tasks": TASKS,
        "input_hash": digest_json([[messages(r, s) for s in TASKS] for r in rows]),
        "max_calls": 240, "max_seconds": 900, "max_new_tokens": 32, "sampler": "argmax",
        "arms": ["base/flat", "base/staged", "lora/flat", "lora/staged"],
        "budget_note": "staged up to two calls vs flat one; not an equal-cost comparison",
        "new_prospective_screen": "All four recalls >=.85 pooled, each split >=.75; JSON>=.99; "
                                  "no missing predictions. These are diagnostic screens, not "
                                  "retroactive changes to historical gates or permission for test.",
        "decision": "If no arm passes, stop this tuning line and defer integration. If passing, "
                    "only justify a new full-development validation, not retraining automatically.",
    }
    DEST.mkdir(parents=True)
    RunRecord._write(DEST / "plan.json", plan)
    print(f"Prepared {len(rows)} samples, maximum 240 local calls, 900 seconds")


def passes(report, split_reports):
    return (report["missing_prediction_count"] == 0 and
            report["structured_output_valid_rate"] >= .99 and
            all(c["recall"] >= .85 for c in report["per_class"].values()) and
            all(c["recall"] >= .75 for m in split_reports.values()
                for c in m["per_class"].values()))


def run():
    plan = json.loads((DEST / "plan.json").read_text())
    if sha256_file(Path(__file__)) != plan["code_sha256"]:
        raise ValueError("code drift")
    for p, digest in plan["source_hashes"].items():
        if sha256_file(Path(p)) != digest:
            raise ValueError("source drift")
    if (asset_hashes(MODEL) != plan["model_assets"] or
            asset_hashes(ADAPTER) != plan["adapter_assets"] or
            environment() != plan["environment"]):
        raise ValueError("weight/environment drift")
    rows = select_rows()
    if digest_json([[messages(r, s) for s in TASKS] for r in rows]) != plan["input_hash"]:
        raise ValueError("input drift")
    journal = RunRecord(DEST / "calls.jsonl", {"plan_sha256": sha256_file(DEST / "plan.json")})
    signal.alarm(plan["max_seconds"])
    import mlx.core as mx
    from mlx_lm import generate, load

    count = 0
    reports = {}
    for model_name in ("base", "lora"):
        model, tokenizer = load(MODEL, adapter_path=str(ADAPTER) if model_name == "lora" else None)

        def call(row, stage, arm):
            nonlocal count
            if count >= plan["max_calls"]:
                raise RuntimeError("call cap reached")
            count += 1
            msg = messages(row, stage)
            journal.append({"call": count, "status": "started", "arm": arm,
                            "sample_id": row["sample_id"], "stage": stage,
                            "messages_sha256": digest_json(msg)})
            rendered = tokenizer.apply_chat_template(msg, tokenize=False,
                                                      add_generation_prompt=True,
                                                      enable_thinking=False)
            text = generate(model, tokenizer, prompt=rendered, max_tokens=32, verbose=False)
            label, valid = parse(text, stage)
            journal.append({"call": count, "status": "finished", "arm": arm,
                            "sample_id": row["sample_id"], "stage": stage,
                            "raw_output": text, "label": label, "valid": valid})
            return label, valid

        for mode in ("flat", "staged"):
            arm = model_name + "/" + mode
            output = RunRecord(DEST / f"{model_name}-{mode}.jsonl",
                               {"plan_sha256": sha256_file(DEST / "plan.json"), "arm": arm})
            arm_predictions = []
            before = count
            for row in rows:
                started = time.monotonic()
                label, valid = call(row, "flat" if mode == "flat" else "route", arm)
                if mode == "staged" and label == "in_scope" and valid:
                    label, valid = call(row, "polarity", arm)
                prediction = {"sample_id": row["sample_id"], "label": label,
                              "structured_output_valid": valid,
                              "latency_ms": (time.monotonic() - started) * 1000}
                output.append(prediction)
                arm_predictions.append(prediction)
            output.complete()
            report = classification_report(rows, arm_predictions)
            split_reports = {}
            for split in ("dev", "hard_dev"):
                subset = [r for r in rows if r["audit_split"] == split]
                ids = {r["sample_id"] for r in subset}
                split_reports[split] = classification_report(
                    subset, [r for r in arm_predictions if r["sample_id"] in ids])
            reports[arm] = {"pooled": report, "splits": split_reports,
                            "calls": count - before, "screen_pass": passes(report, split_reports)}
            summary = {"f1": report["macro_f1"], "pass": passes(report, split_reports)}
            print(arm, json.dumps(summary),
                  flush=True)
        model = tokenizer = None
        gc.collect()
        mx.clear_cache()
    journal.complete()
    decision = ("full_dev_validation_only" if any(r["screen_pass"] for r in reports.values())
                else "defer_tuning")
    RunRecord._write(DEST / "report.json", {"arms": reports, "actual_calls": count,
                     "plan_sha256": sha256_file(DEST / "plan.json"),
                     "decision": decision,
                     "test_promoted": False, "paid_api_calls": 0})
    signal.alarm(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run"])
    args = parser.parse_args()
    prepare() if args.action == "prepare" else run()
