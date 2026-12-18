from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from .hardcase_builder import hard_data_dir
from .predict_local import _messages, _parse_label
from .run_record import RunRecord, asset_hashes, digest_json, environment
from .schema import DatasetPaths, experiment_root, load_jsonl, sha256_file


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run an MLX base or LoRA PP-FT classifier.")
    parser.add_argument("--model", required=True)
    parser.add_argument("--adapter")
    parser.add_argument(
        "--split", choices=["dev", "test", "integration", "hard_dev"], required=True
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--few-shot", action="store_true")
    parser.add_argument("--limitations-profile", choices=["keep", "remove"], default="keep")
    parser.add_argument("--prompt-profile", choices=["default", "boundary-v2"], default="default")
    parser.add_argument("--max-new-tokens", type=int, default=32)
    parser.add_argument("--limit", type=int)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.split in {"test", "integration"}:
        raise SystemExit("Development gate has not passed; held-out model evaluation is disabled.")
    if args.max_new_tokens < 1:
        raise SystemExit("--max-new-tokens must be positive")
    if args.output.exists() or Path(str(args.output) + ".run").exists():
        raise SystemExit("Output already reserved; choose a new run path.")
    try:
        from mlx_lm import generate, load
    except ImportError as error:
        raise SystemExit("Install requirements-train.txt in .venv-ft.") from error

    source = (
        hard_data_dir() / "hard_dev.jsonl"
        if args.split == "hard_dev"
        else DatasetPaths(experiment_root()).split(args.split)
    )
    rows = load_jsonl(source)
    if args.limit is not None:
        if args.limit < 1:
            raise SystemExit("--limit must be positive")
        rows = rows[: args.limit]
    messages = [
        _messages(row, few_shot=args.few_shot, prompt_profile=args.prompt_profile,
                  limitations_profile=args.limitations_profile) for row in rows
    ]
    record = RunRecord(
        args.output,
        {
            "schema_version": 1,
            "config": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
            "source_sha256": sha256_file(source),
            "messages_sha256": digest_json(messages),
            "sample_ids": [row["sample_id"] for row in rows],
            "model_assets": asset_hashes(args.model),
            "adapter_assets": asset_hashes(args.adapter) if args.adapter else None,
            "environment": environment(),
            "code_hashes": {p.name: sha256_file(p) for p in Path(__file__).parent.glob("*.py")},
            "decoding": {"sampler": "mlx default argmax", "enable_thinking": False},
        },
    )
    model, tokenizer = load(args.model, adapter_path=args.adapter)
    for row, message in zip(rows, messages, strict=True):
        rendered = tokenizer.apply_chat_template(
            message,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        started = time.perf_counter()
        completion = generate(
            model,
            tokenizer,
            prompt=rendered,
            max_tokens=args.max_new_tokens,
            verbose=False,
        )
        label, structured_output_valid = _parse_label(completion)
        record.append(
            {
                "sample_id": row["sample_id"],
                "label": label,
                "structured_output_valid": structured_output_valid,
                "latency_ms": (time.perf_counter() - started) * 1000,
                "raw_output": completion,
            }
        )
    record.complete()
    print(json.dumps({"predictions": record.count, "output": str(args.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
