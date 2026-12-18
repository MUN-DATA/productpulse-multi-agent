from __future__ import annotations

import argparse
import json
from pathlib import Path

from .schema import DatasetPaths, experiment_root, load_jsonl, prompt_messages


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train an explicit base model with LoRA SFT on PP-FT-D."
    )
    parser.add_argument(
        "--model", required=True, help="Open-weight instruction model ID or local path"
    )
    parser.add_argument("--revision", required=True, help="Immutable model commit or local digest")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--epochs", type=float, default=3.0)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--rank", type=int, default=16)
    parser.add_argument("--alpha", type=int, default=32)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--gradient-accumulation", type=int, default=16)
    parser.add_argument("--seed", type=int, default=20261116)
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run one optimizer step on 32 train and 8 dev rows; never a reportable result.",
    )
    return parser.parse_args()


def _training_rows(rows):
    return [
        {
            "prompt": prompt_messages(row),
            "completion": [
                {
                    "role": "assistant",
                    "content": json.dumps({"label": row["label"]}, sort_keys=True),
                }
            ],
            "scenario_family_id": row["scenario_family_id"],
        }
        for row in rows
    ]


def main() -> int:
    args = parse_args()
    try:
        import torch
        from datasets import Dataset
        from peft import LoraConfig
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from trl import SFTConfig, SFTTrainer
    except ImportError as error:
        raise SystemExit(
            "Training dependencies are absent. Install requirements-train.txt "
            "in a dedicated .venv-ft."
        ) from error

    paths = DatasetPaths(experiment_root())
    train_rows = load_jsonl(paths.split("train"))
    dev_rows = load_jsonl(paths.split("dev"))
    if args.smoke:
        train_rows = train_rows[:32]
        dev_rows = dev_rows[:8]
    tokenizer = AutoTokenizer.from_pretrained(args.model, revision=args.revision, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    use_bf16 = torch.backends.mps.is_available() or torch.cuda.is_available()
    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        revision=args.revision,
        dtype=torch.bfloat16 if use_bf16 else torch.float32,
        attn_implementation="sdpa",
    )
    peft_config = LoraConfig(
        r=args.rank,
        lora_alpha=args.alpha,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules="all-linear",
    )
    config = SFTConfig(
        output_dir=str(args.output_dir),
        num_train_epochs=args.epochs,
        max_steps=1 if args.smoke else -1,
        learning_rate=args.learning_rate,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        gradient_accumulation_steps=args.gradient_accumulation,
        eval_strategy="steps" if args.smoke else "epoch",
        eval_steps=1 if args.smoke else None,
        save_strategy="no" if args.smoke else "epoch",
        load_best_model_at_end=not args.smoke,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        seed=args.seed,
        report_to="none",
        max_length=512,
        completion_only_loss=True,
        bf16=use_bf16,
        gradient_checkpointing=False,
        dataloader_num_workers=0,
        dataloader_pin_memory=False,
    )
    trainer = SFTTrainer(
        model=model,
        args=config,
        train_dataset=Dataset.from_list(_training_rows(train_rows)),
        eval_dataset=Dataset.from_list(_training_rows(dev_rows)),
        processing_class=tokenizer,
        peft_config=peft_config,
    )
    trainer.train()
    trainer.save_model(str(args.output_dir / "adapter"))
    tokenizer.save_pretrained(str(args.output_dir / "adapter"))
    metadata = {
        "base_model": args.model,
        "base_model_revision": args.revision,
        "train_samples": len(train_rows),
        "dev_samples": len(dev_rows),
        "test_samples_read": 0,
        "rank": args.rank,
        "alpha": args.alpha,
        "epochs": args.epochs,
        "learning_rate": args.learning_rate,
        "seed": args.seed,
        "smoke_only": args.smoke,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "training-metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
