"""CPU-only audit of existing training exports; never opens held-out splits."""

import json
from pathlib import Path

from transformers import AutoTokenizer


def main():
    root = Path(__file__).resolve().parents[1]
    tokenizer = AutoTokenizer.from_pretrained(
        root.parents[1] / ".model-cache/qwen3-1.7b-mlx-4bit", local_files_only=True
    )
    results = {}
    for directory in sorted((root / "outputs").glob("mlx-data*")):
        for split in ("train", "valid"):
            path = directory / f"{split}.jsonl"
            if not path.exists():
                continue
            count = mismatch = truncated = lost_labels = prefix_errors = prefill_errors = 0
            max_length = 0
            for line in path.read_text().splitlines():
                messages = json.loads(line)["messages"]
                tokens = tokenizer.apply_chat_template(messages, return_dict=False)
                prefix = tokenizer.apply_chat_template(
                    messages[:-1], add_generation_prompt=True, return_dict=False
                )
                inference = tokenizer.apply_chat_template(
                    messages[:-1],
                    add_generation_prompt=True,
                    enable_thinking=False,
                    return_dict=False,
                )
                count += 1
                mismatch += prefix != inference
                prefix_errors += tokens[:len(prefix)] != prefix
                prefill_errors += tokens[:len(inference)] != inference
                truncated += len(tokens) > 512
                max_length = max(max_length, len(tokens))
                supervised = tokenizer.decode(tokens[len(prefix) : 512])
                lost_labels += messages[-1]["content"] not in supervised
            results[f"{directory.name}/{split}"] = {
                "count": count,
                "prefix_mismatch": mismatch,
                "truncated": truncated,
                "missing_complete_label": lost_labels,
                "training_prefix_errors": prefix_errors,
                "inference_prefill_not_training_prefix": prefill_errors,
                "max_tokens": max_length,
            }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
