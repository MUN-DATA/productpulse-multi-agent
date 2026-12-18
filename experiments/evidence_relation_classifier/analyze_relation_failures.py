"""Development-only error localization and same-input baseline comparison."""

import argparse
import copy
import json
from collections import Counter, defaultdict
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.export_mlx_v3 import _balanced_replay
from experiments.evidence_relation_classifier.productpulse_ft.metrics import classification_report
from experiments.evidence_relation_classifier.productpulse_ft.predict_local import _messages
from experiments.evidence_relation_classifier.productpulse_ft.rule_baseline import classify
from experiments.evidence_relation_classifier.productpulse_ft.run_record import digest_json
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    experiment_root,
    load_jsonl,
    read_jsonl,
    sha256_file,
)

ROOT = experiment_root()
RUN = ROOT / "outputs/train-field-ablation-20261120-v3"


def checked_predictions(path, gold, source, few_shot):
    directory = Path(str(path) + ".run")
    manifest = json.loads((directory / "manifest.json").read_text())
    completed = json.loads((directory / "completed.json").read_text())
    rows = read_jsonl(path)
    if (completed["output_sha256"] != sha256_file(path) or
            completed["predictions"] != len(gold) or
            [r["sample_id"] for r in rows] != [r["sample_id"] for r in gold]):
        raise ValueError("incomplete or modified predictions")
    if manifest["source_sha256"] != sha256_file(source):
        raise ValueError("source drift")
    messages = [_messages(r, few_shot=few_shot, limitations_profile="remove") for r in gold]
    if manifest["messages_sha256"] != digest_json(messages):
        raise ValueError("unexpected prompt or input")
    config = manifest["config"]
    if (config["max_new_tokens"] != 32 or config["few_shot"] != few_shot or
            bool(config["adapter"]) == few_shot):
        raise ValueError("unexpected baseline configuration")
    return rows, manifest


def analyze():
    sources = {"train": ROOT / "data/train.jsonl", "hard_train": ROOT / "data_v2/hard_train.jsonl",
               "remediation": ROOT / "data_v4/remediation_train.jsonl",
               "dev": ROOT / "data/dev.jsonl", "hard_dev": ROOT / "data_v2/hard_dev.jsonl"}
    data = {key: load_jsonl(path) for key, path in sources.items()}
    replay = _balanced_replay(data["train"], per_label=64)
    report = {"source_hashes": {key: sha256_file(p) for key, p in sources.items()},
              "training_coverage": {}, "splits": {},
              "review_method": "deterministic grouping plus Codex-assisted non-blind analysis; "
                               "not independent human review"}
    for name, rows in {"base_train": data["train"], "hard_train": data["hard_train"],
                       "last_epoch": replay + data["remediation"]}.items():
        report["training_coverage"][name] = {
            "rationale_counts": dict(Counter(r["rationale_code"] for r in rows)),
            "family_count": len({r["scenario_family_id"] for r in rows}),
            "samples": len(rows)}
    reference = None
    for split in ("dev", "hard_dev"):
        gold = data[split]
        result = {"metrics": {}, "error_groups": {}, "raw_errors": []}
        predictions = {}
        for name, few_shot, path in [
            ("lora_nohint", False, RUN / f"predict-remove-{split}.jsonl"),
            ("fewshot_nohint", True,
             ROOT / f"outputs/fair-nohint-fewshot-{split}-20261120.jsonl"),
        ]:
            predicted, manifest = checked_predictions(path, gold, sources[split], few_shot)
            comparable = {key: manifest[key] for key in
                          ("model_assets", "decoding", "environment", "code_hashes")}
            if reference is None:
                reference = comparable
            if reference != comparable:
                raise ValueError("model, decoding, environment or prediction code differs")
            predictions[name] = predicted
        rules = []
        for row in gold:
            clean = copy.deepcopy(row)
            clean.pop("label")
            clean.pop("rationale_code")
            clean["evidence"].pop("limitations")
            label, reason = classify(clean)
            rules.append({"sample_id": row["sample_id"], "label": label,
                          "structured_output_valid": True, "reason": reason})
        predictions["rule_nohint"] = rules
        for name, predicted in predictions.items():
            result["metrics"][name] = classification_report(gold, predicted)
            groups = defaultdict(Counter)
            for row, pred in zip(gold, predicted, strict=True):
                groups[row["rationale_code"]][pred["label"]] += 1
                if pred["label"] != row["label"]:
                    result["raw_errors"].append({
                        "approach": name, "sample_id": row["sample_id"],
                        "family": row["scenario_family_id"], "rationale": row["rationale_code"],
                        "expected": row["label"], "predicted": pred["label"],
                        "hypothesis": row["hypothesis"], "evidence": row["evidence"],
                    })
            result["error_groups"][name] = {key: dict(value) for key, value in groups.items()}
        result["rule_predictions"] = rules
        report["splits"][split] = result
    report["comparable_configuration"] = reference
    report["limitation"] = (
        "one warm-start candidate, one prompt baseline; no causal proof of "
        "training-data deficiency and no held-out generalization claim"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = analyze()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps({split: {name: {"f1": m["macro_f1"],
                                    "contradict": m["per_class"]["contradict"]["recall"]}
                             for name, m in result["metrics"].items()}
                      for split, result in report["splits"].items()}, indent=2))
