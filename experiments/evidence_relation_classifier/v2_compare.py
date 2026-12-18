"""Post-inference evaluator for the frozen zero-shot/Few-shot development comparison."""

import json
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier import v2_fewshot as few
from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file
from experiments.evidence_relation_classifier.v2_score import score


def journal(path, expected):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    completion = json.loads(Path(str(path) + ".run/completed.json").read_text())
    if completion != {"predictions": len(rows), "output_sha256": sha256_file(path)}:
        raise ValueError("journal integrity failure")
    starts = [r for r in rows if r["status"] == "started"]
    ends = [r for r in rows if r["status"] == "finished"]
    if len(starts) != expected or len(ends) != expected or len(rows) != 2 * expected:
        raise ValueError("incomplete run")
    if [(r["call"], r["sample_id"]) for r in starts] != [(r["call"], r["sample_id"]) for r in ends]:
        raise ValueError("call identity mismatch")
    return ends


def main():
    old_plan = json.loads((base.DEST / "plan.json").read_text())
    new_plan = json.loads((few.DEST / "plan.json").read_text())
    if (
        old_plan["model_assets"] != new_plan["fingerprints"]["model"]
        or old_plan["environment"] != new_plan["fingerprints"]["environment"]
        or old_plan["source_hashes"] != new_plan["fingerprints"]["runtime"]
        or old_plan["code_sha256"] != new_plan["fingerprints"]["base_code"]
        or any(old_plan[k] != new_plan[k] for k in ("max_tokens", "sampler", "thinking"))
    ):
        raise ValueError("comparison configuration mismatch")
    truth_path = base.DATA / "golden/dev.jsonl"
    truth = [json.loads(line) for line in truth_path.read_text().splitlines()]
    old = [r for r in journal(base.DEST / "calls.jsonl", 36) if r["split"] == "dev"]
    new = journal(few.DEST / "calls.jsonl", 12)
    result = {
        "arms": {},
        "changes": [],
        "golden_sha256": sha256_file(truth_path),
        "evaluator_sha256": sha256_file(Path(__file__)),
        "paid_api_calls": 0,
        "new_model_calls": 12,
        "limitation": "12 development pairs in 4 families; not independent test or LoRA gain",
    }
    for name, rows in (("zero_shot", old), ("few_shot", new)):
        result["arms"][name] = {
            **score(truth, rows),
            "input_tokens": sum(r["input_tokens"] for r in rows),
            "output_tokens_reencoded": sum(r["output_tokens_reencoded"] for r in rows),
            "generation_seconds": sum(r["latency_ms"] for r in rows) / 1000,
        }
    a, b = [{r["sample_id"]: r["label"] for r in rows} for rows in (old, new)]
    for row in truth:
        result["changes"].append(
            {
                "sample_id": row["sample_id"],
                "truth": row["label"],
                "zero_shot": a[row["sample_id"]],
                "few_shot": b[row["sample_id"]],
            }
        )
    RunRecord._write(few.DEST / "comparison.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
