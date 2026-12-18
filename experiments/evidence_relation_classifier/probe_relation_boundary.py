"""Paired diagnostic probes on already-used hard dev; never a quality benchmark."""

import json
import re
import time
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.predict_local import (
    _messages,
    _parse_label,
)
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    digest_json,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    experiment_root,
    load_jsonl,
    sha256_file,
)

ROOT = experiment_root()
OUT = ROOT / "outputs/boundary-probe-20261120.jsonl"
MODEL = ".model-cache/qwen3-1.7b-mlx-4bit"
ADAPTER = ROOT / "outputs/clean-base-nohint-pilot-20261120/adapter"


def probes():
    rows = load_jsonl(ROOT / "data_v2/hard_dev.jsonl")
    selected = [r for r in rows if r["rationale_code"] in
                {"alternative_upstream_exact_scope", "exact_mechanism"}]
    result = []
    for row in selected:
        mechanism = re.search(r"introduced a (.*?) issue and", row["hypothesis"]["text"])[1]
        for variant in ("original", "train_wording", "atomic_claim", "both"):
            copy = json.loads(json.dumps(row))
            if variant in {"train_wording", "both"}:
                if row["label"] == "contradict":
                    alternative = re.search(
                        r"population, (.*?) fails first", row["evidence"]["text"]
                    )[1]
                    copy["evidence"]["text"] = (
                        f"The exact target users fail in {alternative} "
                        f"before requests reach {mechanism}."
                    )
                else:
                    copy["evidence"]["text"] = (
                        f"Target sessions reach {mechanism} "
                        "and fail there during the measured window."
                    )
            if variant in {"atomic_claim", "both"}:
                scope = row["hypothesis"]["target_scope"]
                copy["hypothesis"]["text"] = (
                    f"The observed failures occurred in the {mechanism} step for "
                    f"{scope['cohort']} on {scope['platform']} in {scope['region']}."
                )
            result.append({"source_sample_id": row["sample_id"], "variant": variant,
                           "expected_label": row["label"],
                           "messages": _messages(copy, few_shot=False,
                                                 limitations_profile="remove")})
    return result


def main():
    cases = probes()
    record = RunRecord(OUT, {
        "purpose": "localization, not held-out evaluation or candidate selection",
        "factors": "2x2: evidence phrasing and atomic versus compound hypothesis",
        "interpretation": "atomic claim changes scope; not semantic-equivalent ablation",
        "source_sha256": sha256_file(ROOT / "data_v2/hard_dev.jsonl"),
        "code_sha256": sha256_file(Path(__file__)),
        "messages_sha256": digest_json(cases), "environment": environment(),
        "model_assets": asset_hashes(MODEL), "adapter_assets": asset_hashes(ADAPTER),
        "decoding": {"max_tokens": 32, "thinking": False, "sampler": "argmax"},
    })
    from mlx_lm import generate, load
    model, tokenizer = load(MODEL, adapter_path=str(ADAPTER))
    for case in cases:
        prompt = tokenizer.apply_chat_template(case["messages"], tokenize=False,
                                                add_generation_prompt=True, enable_thinking=False)
        start = time.monotonic()
        output = generate(model, tokenizer, prompt=prompt, max_tokens=32, verbose=False)
        label, valid = _parse_label(output)
        record.append({**case, "predicted_label": label, "valid": valid, "raw_output": output,
                       "seconds": time.monotonic() - start})
    record.complete()
    print(f"Completed {record.count} diagnostic predictions")


if __name__ == "__main__":
    main()
