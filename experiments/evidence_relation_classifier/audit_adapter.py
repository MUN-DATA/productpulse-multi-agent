"""Verify actual local adapter tensors and effect, using one development input."""

import argparse
import json
from pathlib import Path

import mlx.core as mx
from mlx.utils import tree_flatten
from mlx_lm import load
from mlx_lm.tuner.utils import load_adapters

from experiments.evidence_relation_classifier.productpulse_ft.predict_local import _messages
from experiments.evidence_relation_classifier.productpulse_ft.run_record import asset_hashes
from experiments.evidence_relation_classifier.productpulse_ft.schema import (
    experiment_root,
    load_jsonl,
)


def audit(model_path, adapter_path):
    model, tokenizer = load(model_path)
    row = load_jsonl(experiment_root() / "data/dev.jsonl")[0]
    tokens = tokenizer.apply_chat_template(_messages(row, few_shot=False),
                                           add_generation_prompt=True, enable_thinking=False)
    x = mx.array([tokens])
    before = model(x)[:, -1, :].astype(mx.float32)
    mx.eval(before)
    load_adapters(model, adapter_path)
    stored = mx.load(str(Path(adapter_path) / "adapters.safetensors"))
    loaded = dict(tree_flatten(model.parameters()))
    expected_keys = {k for k in loaded if k.endswith(("lora_a", "lora_b"))}
    mismatched = [k for k, v in stored.items() if k not in loaded or
                  v.shape != loaded[k].shape or not mx.array_equal(v, loaded[k]).item()]
    missing = sorted(expected_keys - stored.keys())
    after = model(x)[:, -1, :].astype(mx.float32)
    delta = mx.max(mx.abs(after - before)).item()
    report = {"model_assets": asset_hashes(model_path),
              "adapter_assets": asset_hashes(adapter_path),
              "tensor_count": len(stored), "expected_lora_tensor_count": len(expected_keys),
              "missing_keys": missing, "mismatched_keys": mismatched,
              "nonzero_b_tensors": sum(bool(mx.any(v != 0).item()) for k, v in stored.items()
                                       if k.endswith("lora_b")),
              "probe_sample_id": row["sample_id"], "max_logit_delta": delta,
              "passed": bool(stored) and not missing and not mismatched and delta > 0}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("audit output already exists")
    report = audit(args.model, args.adapter)
    with args.output.open("x") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps({k: v for k, v in report.items() if not k.endswith("assets")}))
    raise SystemExit(0 if report["passed"] else 1)
