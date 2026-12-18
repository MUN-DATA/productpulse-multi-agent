"""Opt-in MLX training entry; inject balanced batches without editing MLX installation."""

import argparse
import json
import sys
from pathlib import Path

from experiments.evidence_relation_classifier.balanced_batches import make_iterator
from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    if config.get("batch_size") != 3 or config.get("grad_accumulation_steps", 1) != 1:
        raise ValueError("requires batch3 and one update per batch")
    if not config.get("train") or config.get("resume_adapter_file"):
        raise ValueError("fresh-base training only")
    destination = Path(config["adapter_path"])
    if destination.exists():
        raise FileExistsError("refusing existing adapter output")
    records = [
        json.loads(s) for s in (Path(config["data"]) / "train.jsonl").read_text().splitlines()
    ]
    import mlx.core as mx
    from mlx_lm import lora
    from mlx_lm.tuner.trainer import iterate_batches

    original_train = lora.train
    journal = RunRecord(
        destination.parent / "balanced-exposure.jsonl",
        {"config": str(args.config), "scope": "yielded training batches, not completed updates"},
    )

    def train(**kwargs):
        kwargs["iterate_batches"] = make_iterator(
            kwargs["train_dataset"], records, config["seed"], journal, iterate_batches, mx.array
        )
        return original_train(**kwargs)

    original_argv = sys.argv
    lora.train = train
    sys.argv = [sys.argv[0], "--config", str(args.config)]
    try:
        lora.main()
    finally:
        lora.train = original_train
        sys.argv = original_argv
    journal.complete()


if __name__ == "__main__":
    main()
