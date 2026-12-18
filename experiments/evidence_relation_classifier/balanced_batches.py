"""Explicit single-process, three-class training batches; no hidden resampling."""

import hashlib
import json
import random
from collections import Counter

LABELS = ("supported", "refuted", "insufficient")


def label_of(record):
    messages = record["messages"]
    if messages[-1]["role"] != "assistant":
        raise ValueError("training target must be the final assistant message")
    target = json.loads(messages[-1]["content"])
    if set(target) != {"label"} or target["label"] not in LABELS:
        raise ValueError("unexpected training label")
    return target["label"]


def epoch_indices(labels, seed, epoch):
    counts = Counter(labels)
    if set(counts) != set(LABELS) or len(set(counts.values())) != 1:
        raise ValueError("equal nonempty class populations required; no oversampling")
    rng = random.Random(seed + epoch)
    pools = [[i for i, label in enumerate(labels) if label == name] for name in LABELS]
    for pool in pools:
        rng.shuffle(pool)
    batches = []
    for values in zip(*pools):
        batch = list(values)
        rng.shuffle(batch)
        batches.append(batch)
    rng.shuffle(batches)
    return batches


def make_iterator(train_dataset, records, seed, journal, fallback, array):
    """Inject into MLX train(iterate_batches=...), never patch the installed package.

    Validation retains the original iterator. A yielded-batch ledger proves exposure,
    not optimizer completion: the trainer can fail after yielding and before updating.
    """
    labels = [label_of(r) for r in records]
    epoch_indices(labels, seed, 0)
    if len(train_dataset) != len(records):
        raise ValueError("dataset/manifest count mismatch")
    # Fail closed on MLX dataset layout changes or order mismatches.
    if any(train_dataset._data[i] != r for i, r in enumerate(records)):
        raise ValueError("dataset/manifest order mismatch")

    def iterate(dataset, batch_size, max_seq_length, loop=False, seed=None, comm_group=None):
        if not loop:
            yield from fallback(
                dataset, batch_size, max_seq_length, loop=loop, seed=seed, comm_group=comm_group
            )
            return
        if dataset is not train_dataset or batch_size != 3:
            raise ValueError("balanced training requires the bound dataset and batch size 3")
        if comm_group is not None and comm_group.size() != 1:
            raise ValueError("distributed balancing not implemented")
        epoch = 0
        while True:
            for batch_number, indices in enumerate(epoch_indices(labels, training_seed, epoch)):
                processed = [dataset[i] for i in indices]
                tokens, offsets = zip(*processed)
                lengths = [len(t) for t in tokens]
                if any(n > max_seq_length for n in lengths):
                    raise ValueError("balanced batch would truncate supervision")
                if any(not 0 <= offset < length for offset, length in zip(offsets, lengths)):
                    raise ValueError("invalid supervision offset")
                width = min(max_seq_length, 1 + 32 * ((max(lengths) + 31) // 32))
                padded = [list(t) + [0] * (width - len(t)) for t in tokens]
                journal.append(
                    {
                        "status": "batch_yielded",
                        "epoch": epoch,
                        "batch": batch_number,
                        "indices": indices,
                        "labels": [labels[i] for i in indices],
                        "record_hashes": [
                            hashlib.sha256(
                                json.dumps(records[i], sort_keys=True).encode()
                            ).hexdigest()
                            for i in indices
                        ],
                        "lengths": lengths,
                        "offsets": list(offsets),
                        "padded_width": width,
                    }
                )
                yield array(padded), array(list(zip(offsets, lengths)))
            epoch += 1

    training_seed = seed
    return iterate
