from itertools import islice
from types import SimpleNamespace

import pytest

from experiments.evidence_relation_classifier.balanced_batches import (
    LABELS,
    epoch_indices,
    make_iterator,
)


def test_epochs_cover_every_row_exactly_once_with_three_classes():
    labels = list(LABELS) * 23
    for epoch in range(8):
        batches = epoch_indices(labels, 20261120, epoch)
        assert len(batches) == 23
        assert sorted(i for b in batches for i in b) == list(range(69))
        assert all({labels[i] for i in b} == set(LABELS) for b in batches)
    assert epoch_indices(labels, 1, 0) == epoch_indices(labels, 1, 0)
    assert epoch_indices(labels, 1, 0) != epoch_indices(labels, 1, 1)


def test_unbalanced_population_is_not_silently_duplicated():
    with pytest.raises(ValueError):
        epoch_indices(["supported", "refuted"], 1, 0)


def setup():
    records = [
        {"messages": [{"role": "assistant", "content": '{"label":"' + x + '"}'}]} for x in LABELS
    ] * 2

    class Dataset:
        _data = records

        def __len__(self):
            return len(records)

        def __getitem__(self, i):
            return [1, 2, 3, i + 4], 2

    return records, Dataset()


def test_iterator_uses_bound_data_and_preserves_supervision_offsets():
    records, dataset = setup()
    journal = []
    it = make_iterator(dataset, records, 5, journal, lambda *a, **k: iter(["validation"]), list)
    batches = list(islice(it(dataset, 3, 64, loop=True), 5))
    assert len(journal) == 5
    assert all(set(r["labels"]) == set(LABELS) for r in journal)
    assert batches[0][1] == [(2, 4)] * 3
    assert list(it(object(), 3, 64, loop=False)) == ["validation"]
    with pytest.raises(ValueError, match="bound dataset"):
        next(it(object(), 3, 64, loop=True))
    with pytest.raises(ValueError, match="truncate"):
        next(it(dataset, 3, 2, loop=True))
    with pytest.raises(ValueError, match="distributed"):
        next(it(dataset, 3, 64, loop=True, comm_group=SimpleNamespace(size=lambda: 2)))


def test_manifest_reordering_is_rejected():
    records, dataset = setup()
    with pytest.raises(ValueError, match="order mismatch"):
        make_iterator(dataset, list(reversed(records)), 1, [], None, list)


def test_training_entry_injects_iterator_and_preserves_validation(tmp_path, monkeypatch):
    import json
    import sys
    from types import ModuleType

    from experiments.evidence_relation_classifier import balanced_lora

    records, dataset = setup()
    data = tmp_path / "data"
    data.mkdir()
    (data / "train.jsonl").write_text("\n".join(json.dumps(r) for r in records))
    config = dict(
        batch_size=3,
        grad_accumulation_steps=1,
        train=True,
        seed=3,
        data=str(data),
        adapter_path=str(tmp_path / "adapter"),
    )
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    mlx = ModuleType("mlx")
    mlx.core = SimpleNamespace(array=list)
    package = ModuleType("mlx_lm")
    calls = []

    def original_train(**kwargs):
        iterator = kwargs["iterate_batches"]
        batch = next(iterator(dataset, 3, 64, loop=True))
        calls.append(batch)
        assert list(iterator(object(), 3, 64, loop=False)) == ["unchanged-validation"]

    lora = SimpleNamespace(train=original_train)
    lora.main = lambda: lora.train(train_dataset=dataset)
    package.lora = lora
    trainer = ModuleType("mlx_lm.tuner.trainer")
    trainer.iterate_batches = lambda *a, **k: iter(["unchanged-validation"])
    for name, module in [
        ("mlx", mlx),
        ("mlx.core", mlx.core),
        ("mlx_lm", package),
        ("mlx_lm.tuner", ModuleType("mlx_lm.tuner")),
        ("mlx_lm.tuner.trainer", trainer),
    ]:
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(sys, "argv", ["balanced_lora", "--config", str(path)])
    balanced_lora.main()
    assert len(calls) == 1
    assert lora.train is original_train
    rows = [json.loads(s) for s in (tmp_path / "balanced-exposure.jsonl").read_text().splitlines()]
    assert set(rows[0]["labels"]) == set(LABELS)
    assert (tmp_path / "balanced-exposure.jsonl.run/completed.json").exists()
