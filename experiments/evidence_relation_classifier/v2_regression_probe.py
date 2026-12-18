"""Post-hoc development probes; fixed adapters, no training or held-out access."""

import argparse
import copy
import gc
import json
import signal
from pathlib import Path

from experiments.evidence_relation_classifier import v2_baseline as base
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
    digest_json,
    environment,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

DEST = base.ROOT / "outputs/v2-regression-probe-20261121"
ADAPTERS = {
    "old": base.ROOT / "outputs/v2-training-fit-72steps-20261120/adapter",
    "expanded": base.ROOT / "outputs/v2-expanded-training-plan-20261121/adapter-20261120",
}
REWRITES = {
    "PP-FT2-D-F09-P1": (
        "For z4, manual-review is the selected branch; each request selects exactly one branch.",
        "Request z4 selected manual-review and no other branch; branches are mutually exclusive.",
    ),
    "PP-FT2-D-F09-P2": (
        "For z4, auto-accept is the selected branch; each request selects exactly one branch.",
        "Request z4 selected auto-accept. Because exactly one branch is selected, "
        "z4 did not enter manual-review.",
    ),
    "PP-FT2-D-F10-P1": (
        "On synchronized clocks, t2 download starts at 10:01:05; t2 approval is at 10:01:00.",
        "On synchronized clocks, t2 approval is at 10:01:00 and download at 10:01:05. "
        "Approval is five seconds before download.",
    ),
    "PP-FT2-D-F10-P2": (
        "On synchronized clocks, t2 download starts at 10:01:00; t2 approval is at 10:01:05.",
        "On synchronized clocks, t2 approval is at 10:01:05 and download at 10:01:00. "
        "Approval is five seconds after download.",
    ),
}


def probes():
    result = []
    for split, row in base.rows():
        if split != "dev" or row["sample_id"] not in REWRITES:
            continue
        for name, text in zip(
            ("original", "reordered", "explicit_relation"),
            (row["evidence"]["text"], *REWRITES[row["sample_id"]]),
            strict=True,
        ):
            item = copy.deepcopy(row)
            item["evidence"]["text"] = text
            result.append({"variant": name, "row": item})
    return result


def config():
    return {
        "code": sha256_file(Path(__file__)),
        "base_code": sha256_file(Path(base.__file__)),
        "model": asset_hashes(base.MODEL),
        "adapters": {k: asset_hashes(p) for k, p in ADAPTERS.items()},
        "environment": environment(),
        "inputs": digest_json([base.messages(p["row"]) for p in probes()]),
        "max_seconds": 600,
        "generation_calls": 24,
        "candidate_forward_passes": 24,
        "limits": "Post-hoc probes; explicit relation is preprocessing, not raw equivalence",
        "decision": "Inspect sensitivities only; no promotion or automatic retraining",
    }


def prepare():
    plan = config()
    DEST.mkdir(parents=True, exist_ok=False)
    RunRecord._write(DEST / "plan.json", plan)


def run():
    plan = json.loads((DEST / "plan.json").read_text())
    if plan != config():
        raise ValueError("configuration drift")
    signal.alarm(plan["max_seconds"])
    import mlx.core as mx
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    journal = RunRecord(DEST / "calls.jsonl", {"plan": sha256_file(DEST / "plan.json")})
    for arm, path in ADAPTERS.items():
        model, tokenizer = load(str(base.MODEL), adapter_path=str(path))
        for probe in probes():
            row = probe["row"]
            journal.append(
                {
                    "status": "started",
                    "arm": arm,
                    "variant": probe["variant"],
                    "sample_id": row["sample_id"],
                }
            )
            rendered = tokenizer.apply_chat_template(
                base.messages(row),
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            raw = generate(
                model,
                tokenizer,
                prompt=rendered,
                max_tokens=64,
                sampler=make_sampler(temp=0),
                verbose=False,
            )
            scores = {}
            if probe["variant"] == "original":
                prefix = tokenizer.encode(rendered)
                for label in base.LABELS:
                    tokens = tokenizer.encode(rendered + json.dumps({"label": label}))
                    if tokens[: len(prefix)] != prefix:
                        raise ValueError("token boundary mismatch")
                    logits = model(mx.array([tokens[:-1]]))[0].astype(mx.float32)
                    logp = logits - mx.logsumexp(logits, axis=-1, keepdims=True)
                    selected = logp[
                        mx.arange(len(prefix) - 1, len(tokens) - 1), mx.array(tokens[len(prefix) :])
                    ]
                    mx.eval(selected)
                    scores[label] = {
                        "sum": float(mx.sum(selected).item()),
                        "mean": float(mx.mean(selected).item()),
                        "tokens": len(tokens) - len(prefix),
                    }
            journal.append(
                {
                    "status": "finished",
                    "arm": arm,
                    "variant": probe["variant"],
                    "sample_id": row["sample_id"],
                    "raw_output": raw,
                    "label": base.parse(raw),
                    "scores": scores,
                }
            )
        print(arm, "complete", flush=True)
        model = tokenizer = None
        gc.collect()
        mx.clear_cache()
    journal.complete()
    signal.alarm(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run"])
    args = parser.parse_args()
    {"prepare": prepare, "run": run}[args.action]()
