"""Validate complete, comparable journals before scoring the declared ablation."""

import argparse
import json
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.metrics import classification_report
from experiments.evidence_relation_classifier.productpulse_ft.predict_local import _messages
from experiments.evidence_relation_classifier.productpulse_ft.run_record import digest_json
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    experiment_root,
    load_jsonl,
    read_jsonl,
    sha256_file,
)


def summarize():
    root = experiment_root()
    plan = json.loads((root / "limitations_ablation_plan.json").read_text())
    report = {"plan_sha256": sha256_file(root / "limitations_ablation_plan.json"),
              "splits": {}, "paid_api_calls": 0, "retrained": False}
    reference = None
    for split in plan["splits"]:
        source = root / ("data/dev.jsonl" if split == "dev" else "data_v2/hard_dev.jsonl")
        gold = load_jsonl(source)
        results, indexed = {}, {}
        for profile in plan["profiles"]:
            path = root / f"outputs/audit-20261120-{split}-{profile}.jsonl"
            run = Path(str(path) + ".run")
            manifest = json.loads((run / "manifest.json").read_text())
            completed = json.loads((run / "completed.json").read_text())
            predictions = read_jsonl(path)
            config = manifest["config"]
            if (config["split"] != split or config["limitations_profile"] != profile or
                    any(config[key] != plan[key] for key in
                        ("model", "adapter", "prompt_profile", "few_shot", "max_new_tokens"))):
                raise ValueError("run differs from predeclared plan")
            if completed["predictions"] != len(gold) or len(predictions) != len(gold):
                raise ValueError("incomplete run")
            if completed["output_sha256"] != sha256_file(path):
                raise ValueError("prediction drift")
            if manifest["source_sha256"] != sha256_file(source):
                raise ValueError("development source drift")
            if manifest["sample_ids"] != [r["sample_id"] for r in gold]:
                raise ValueError("sample order drift")
            messages = [_messages(r, few_shot=False, limitations_profile=profile) for r in gold]
            if manifest["messages_sha256"] != digest_json(messages):
                raise ValueError("prompt drift")
            frozen = {k: manifest[k] for k in
                      ("model_assets", "adapter_assets", "environment", "code_hashes", "decoding")}
            if reference is None:
                reference = frozen
            if reference != frozen:
                raise ValueError("model, code, environment or decoding changed across arms")
            metrics = classification_report(gold, predictions)
            metrics["critical_recall_json_gate"] = (
                metrics["per_class"]["contradict"]["recall"] >= .85 and
                metrics["per_class"]["scope_gap"]["recall"] >= .85 and
                metrics["structured_output_valid_rate"] >= .99)
            metrics["family_accuracy"] = {
                family: sum(p["label"] == r["label"] for p, r in zip(predictions, gold, strict=True)
                            if r["scenario_family_id"] == family) /
                sum(r["scenario_family_id"] == family for r in gold)
                for family in sorted({r["scenario_family_id"] for r in gold})}
            # Ensure positional family scoring is not silently using reordered predictions.
            if [p["sample_id"] for p in predictions] != manifest["sample_ids"]:
                raise ValueError("prediction order drift")
            results[profile] = {"metrics": metrics, "output": str(path),
                                "output_sha256": sha256_file(path),
                                "manifest_sha256": sha256_file(run / "manifest.json")}
            indexed[profile] = {p["sample_id"]: p for p in predictions}
        flips = []
        for row in gold:
            key = row["sample_id"]
            before, after = indexed["keep"][key]["label"], indexed["remove"][key]["label"]
            if before != after:
                flips.append({"sample_id": key, "gold": row["label"], "keep": before,
                              "remove": after, "family": row["scenario_family_id"]})
        report["splits"][split] = {"arms": results, "flips": flips,
                                    "flip_count": len(flips), "sample_count": len(gold)}
    report["frozen_assets"] = reference
    report["formal_test_status"] = "Deferred: no promoted candidate; three training seeds absent"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = summarize()
    with args.output.open("x") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps({s: {"flip_count": r["flip_count"],
                         "f1": {p: a["metrics"]["macro_f1"] for p, a in r["arms"].items()}}
                      for s, r in report["splits"].items()}, indent=2))
