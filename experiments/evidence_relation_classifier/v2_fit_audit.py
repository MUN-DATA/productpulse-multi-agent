"""Post-training teacher-forced score and supervision audit; no parameter updates."""

import json
import signal
from pathlib import Path

from experiments.evidence_relation_classifier import v2_fit as fit
from experiments.evidence_relation_classifier.productpulse_ft.run_record import (
    RunRecord,
    asset_hashes,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file

DEST = fit.DEST / "audit"


def main():
    import mlx.core as mx
    from mlx_lm import load
    from mlx_lm.tuner.datasets import ChatDataset

    signal.alarm(600)
    fit.validate()
    DEST.mkdir(exist_ok=False)
    model, tokenizer = load(str(fit.base.MODEL), adapter_path=str(fit.DEST / "adapter"))
    exports = [
        json.loads(line) for line in (fit.DEST / "data/train.jsonl").read_text().splitlines()
    ]
    dataset = ChatDataset(exports, tokenizer, mask_prompt=True)
    runtime = [r for split, r in fit.base.rows() if split == "train"]
    predictions = {
        r["sample_id"]: r
        for r in map(json.loads, (fit.DEST / "predictions.jsonl").read_text().splitlines())
        if r["status"] == "finished"
    }
    journal = RunRecord(
        DEST / "rows.jsonl",
        {
            "code": sha256_file(Path(__file__)),
            "adapter": asset_hashes(fit.DEST / "adapter"),
            "method": "teacher-forced full JSON conditional log probabilities, no decoding override",
            "max_seconds": 600,
            "max_forward_passes": 72,
        },
    )
    for row, exported in zip(runtime, exports, strict=True):
        full, offset = dataset.process(exported)
        prefix = tokenizer.apply_chat_template(
            exported["messages"][:-1],
            add_generation_prompt=True,
            enable_thinking=False,
            return_dict=False,
        )
        truth = json.loads(exported["messages"][-1]["content"])["label"]
        scores = {}
        for label in fit.base.LABELS:
            answer = json.dumps({"label": label})
            rendered = tokenizer.apply_chat_template(
                fit.base.messages(row),
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            tokens = tokenizer.encode(rendered + answer)
            prompt = tokenizer.encode(rendered)
            if tokens[: len(prompt)] != prompt:
                raise ValueError("answer boundary tokenization mismatch")
            logits = model(mx.array([tokens[:-1]]))[0].astype(mx.float32)
            logp = logits - mx.logsumexp(logits, axis=-1, keepdims=True)
            positions = mx.arange(len(prompt) - 1, len(tokens) - 1)
            target = mx.array(tokens[len(prompt) :])
            values = logp[positions, target]
            mx.eval(values)
            scores[label] = {
                "sum_logp": float(mx.sum(values).item()),
                "mean_logp": float(mx.mean(values).item()),
                "tokens": len(target),
            }
        journal.append(
            {
                "sample_id": row["sample_id"],
                "truth": truth,
                "generated": predictions[row["sample_id"]]["label"],
                "training_offset": offset,
                "inference_prefix_length": len(prefix),
                "prefix_match": full[: len(prefix)] == prefix,
                "supervised_text": tokenizer.decode(full[max(1, offset) :]),
                "full_length": len(full),
                "scores": scores,
                "best_sum": max(scores, key=lambda k: scores[k]["sum_logp"]),
            }
        )
        print(row["sample_id"], truth, flush=True)
    journal.complete()
    signal.alarm(0)


if __name__ == "__main__":
    main()
