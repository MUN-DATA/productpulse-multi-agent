"""Check paired training execution and score both final checkpoints without hints."""

import argparse
import json
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.metrics import classification_report
from experiments.evidence_relation_classifier.productpulse_ft.predict_local import _messages
from experiments.evidence_relation_classifier.productpulse_ft.run_record import digest_json
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    load_jsonl,
    read_jsonl,
    sha256_file,
)
from experiments.evidence_relation_classifier.train_field_ablation import DEST, ROOT, validate_plan


def audit_exports(plan):
    keep = read_jsonl(DEST / "keep/train.jsonl")
    remove = read_jsonl(DEST / "remove/train.jsonl")
    if len(keep) != 384 or len(remove) != 384:
        raise ValueError("unexpected training size")
    for left, right in zip(keep, remove, strict=True):
        a, b = left["messages"], right["messages"]
        if a[0] != b[0] or a[2] != b[2]:
            raise ValueError("system or label differs between arms")
        prefix_a, text_a = a[1]["content"].split("\n", 1)
        prefix_b, text_b = b[1]["content"].split("\n", 1)
        payload_a, payload_b = json.loads(text_a), json.loads(text_b)
        del payload_a["evidence"]["limitations"]
        if prefix_a != prefix_b or payload_a != payload_b:
            raise ValueError("more than limitations changed")
    if sha256_file(DEST / "keep/valid.jsonl") != sha256_file(DEST / "remove/valid.jsonl"):
        raise ValueError("validation differs between arms")
    for split in ("train", "valid"):
        indices = [i for batch in plan["schedule"][split] for i in batch["indices"]]
        if sorted(indices) != list(range(len(plan["sample_ids"][split]))):
            raise ValueError("missing or duplicate scheduled examples")


def completed_rows(path):
    run = Path(str(path) + ".run")
    manifest = json.loads((run / "manifest.json").read_text())
    completed = json.loads((run / "completed.json").read_text())
    rows = read_jsonl(path)
    if completed["predictions"] != len(rows) or completed["output_sha256"] != sha256_file(path):
        raise ValueError("incomplete or modified journal")
    return manifest, rows


def score():
    plan = json.loads((DEST / "plan.json").read_text())
    validate_plan(plan)
    audit_exports(plan)
    results = {"plan_sha256": sha256_file(DEST / "plan.json"), "arms": {},
               "scorer_sha256": sha256_file(Path(__file__)),
               "paid_api_calls": 0, "independent_training_seeds": 1}
    all_predictions = {}
    for arm in ("keep", "remove"):
        metadata, trace = completed_rows(DEST / f"train-{arm}.jsonl")
        if metadata != {"plan_sha256": results["plan_sha256"], "profile": arm}:
            raise ValueError("training manifest mismatch")
        for split, repeats in (("train", 1), ("valid", 2)):
            actual = [r for r in trace if r["split"] == split]
            expected = [{"split": split, "batch": i, **spec}
                        for i, spec in enumerate(plan["schedule"][split])] * repeats
            if actual != expected:
                raise ValueError("actual batches differ from frozen schedule")
        trained = json.loads((DEST / f"result-{arm}.json").read_text())
        results["arms"][arm] = {"training": trained, "splits": {}}
        all_predictions[arm] = {}
        for split in ("dev", "hard_dev"):
            source = ROOT / ("data/dev.jsonl" if split == "dev" else "data_v2/hard_dev.jsonl")
            gold = load_jsonl(source)
            path = DEST / f"predict-{arm}-{split}.jsonl"
            manifest, predicted = completed_rows(path)
            config = manifest["config"]
            if (config["limitations_profile"] != "remove" or config["few_shot"] or
                    config["prompt_profile"] != "default" or config["max_new_tokens"] != 32 or
                    config["split"] != split or config["limit"] is not None):
                raise ValueError("unplanned prediction configuration")
            if (manifest["model_assets"] != plan["model_assets"] or
                    manifest["adapter_assets"] != trained["adapter_assets"]):
                raise ValueError("wrong prediction weights")
            if manifest["source_sha256"] != sha256_file(source):
                raise ValueError("prediction source drift")
            expected_messages = [_messages(r, few_shot=False, limitations_profile="remove")
                                 for r in gold]
            if manifest["messages_sha256"] != digest_json(expected_messages):
                raise ValueError("wrong inference input")
            if [p["sample_id"] for p in predicted] != [r["sample_id"] for r in gold]:
                raise ValueError("incomplete or reordered predictions")
            metrics = classification_report(gold, predicted)
            metrics["critical_gate_pass"] = (
                metrics["per_class"]["contradict"]["recall"] >= .85 and
                metrics["per_class"]["scope_gap"]["recall"] >= .85 and
                metrics["structured_output_valid_rate"] >= .99)
            results["arms"][arm]["splits"][split] = metrics
            all_predictions[arm][split] = predicted
    results["paired_flips"] = {
        split: [{"sample_id": a["sample_id"], "keep_training": a["label"],
                 "remove_training": b["label"]}
                for a, b in zip(all_predictions["keep"][split],
                                all_predictions["remove"][split], strict=True)
                if a["label"] != b["label"]]
        for split in ("dev", "hard_dev")}
    results["test_status"] = "Deferred: pilot only, no three-seed or full baseline promotion"
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-exports-only", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.audit_exports_only:
        plan = json.loads((DEST / "plan.json").read_text())
        validate_plan(plan)
        audit_exports(plan)
        print("Paired exports differ only in training limitations; shared schedules are complete.")
    else:
        if args.output is None:
            parser.error("--output required")
        report = score()
        with args.output.open("x") as handle:
            json.dump(report, handle, indent=2)
        print(json.dumps({arm: {split: {"f1": m["macro_f1"],
                                        "contradict": m["per_class"]["contradict"]["recall"],
                                        "scope_gap": m["per_class"]["scope_gap"]["recall"]}
                               for split, m in data["splits"].items()}
                          for arm, data in report["arms"].items()}, indent=2))
