from __future__ import annotations

import argparse
import copy
import json
import time
from pathlib import Path
from typing import Any

from . import LABELS
from .schema import DatasetPaths, experiment_root, load_jsonl, prompt_messages, write_jsonl

FEW_SHOT_EXAMPLES = {
    "support": (
        "The target metric declined in the exact target platform, region, cohort, "
        "and time window."
    ),
    "contradict": "The target metric remained stable in the exact target scope and time window.",
    "scope_gap": "The same metric changed, but only on a different platform or cohort.",
    "irrelevant": "The record concerns a different feature, metric, or non-overlapping period.",
}


def _messages(
    row: dict[str, Any], *, few_shot: bool, prompt_profile: str = "default",
    limitations_profile: str = "keep",
) -> list[dict[str, str]]:
    if limitations_profile not in {"keep", "remove"}:
        raise ValueError("unknown limitations profile")
    messages = prompt_messages(row, profile=prompt_profile)
    if limitations_profile == "remove":
        # Remove only the payload field; preserve every other byte of the prompt.
        messages = copy.deepcopy(messages)
        prefix, payload = messages[1]["content"].split("\n", 1)
        payload = json.loads(payload)
        del payload["evidence"]["limitations"]
        messages[1]["content"] = prefix + "\n" + json.dumps(
            payload, ensure_ascii=False, sort_keys=True
        )
    if few_shot:
        demonstrations: list[dict[str, str]] = []
        for label, text in FEW_SHOT_EXAMPLES.items():
            demonstrations.extend(
                [
                    {"role": "user", "content": text},
                    {"role": "assistant", "content": json.dumps({"label": label})},
                ]
            )
        messages = [messages[0], *demonstrations, messages[1]]
    return messages


def _parse_label(text: str) -> tuple[str, bool]:
    try:
        payload = json.loads(text.strip())
        valid_shape = isinstance(payload, dict) and set(payload) == {"label"}
        label = payload.get("label") if valid_shape else None
    except json.JSONDecodeError:
        label = None
    valid = label in LABELS
    return (label if valid else "abstain", valid)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a local base or LoRA PP-FT classifier.")
    parser.add_argument("--model", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--adapter")
    parser.add_argument("--split", choices=["dev", "test", "integration"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--few-shot", action="store_true")
    parser.add_argument(
        "--prompt-profile", choices=["default", "boundary-v2"], default="default"
    )
    parser.add_argument("--max-new-tokens", type=int, default=32)
    parser.add_argument("--limit", type=int)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.split in {"test", "integration"}:
        raise SystemExit("Held-out evaluation is gated; legacy runner is development-only.")
    try:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as error:
        raise SystemExit(
            "Inference dependencies are absent. Install requirements-train.txt "
            "in a dedicated .venv-ft."
        ) from error

    paths = DatasetPaths(experiment_root())
    rows = load_jsonl(paths.split(args.split))
    if args.limit is not None:
        if args.limit < 1:
            raise SystemExit("--limit must be positive")
        rows = rows[: args.limit]
    tokenizer = AutoTokenizer.from_pretrained(args.model, revision=args.revision, use_fast=True)
    device = (
        "mps"
        if torch.backends.mps.is_available()
        else ("cuda" if torch.cuda.is_available() else "cpu")
    )
    dtype = torch.bfloat16 if device in {"mps", "cuda"} else torch.float32
    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        revision=args.revision,
        dtype=dtype,
        attn_implementation="sdpa",
    ).to(device)
    if args.adapter:
        model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()
    predictions: list[dict[str, Any]] = []
    for row in rows:
        messages = _messages(
            row, few_shot=args.few_shot, prompt_profile=args.prompt_profile
        )
        rendered = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        inputs = tokenizer(rendered, return_tensors="pt").to(model.device)
        started = time.perf_counter()
        with torch.inference_mode():
            generated = model.generate(
                **inputs,
                max_new_tokens=args.max_new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
            )
        latency_ms = (time.perf_counter() - started) * 1000
        completion = tokenizer.decode(
            generated[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True
        )
        label, structured_output_valid = _parse_label(completion)
        predictions.append(
            {
                "sample_id": row["sample_id"],
                "label": label,
                "structured_output_valid": structured_output_valid,
                "latency_ms": latency_ms,
                "raw_output": completion,
            }
        )
    write_jsonl(args.output, predictions)
    print(json.dumps({"predictions": len(predictions), "output": str(args.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
