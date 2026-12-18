from __future__ import annotations

# ruff: noqa: E402
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.evidence_relation_classifier.productpulse_ft.dataset_builder import (
    build,  # noqa: E402
)
from experiments.evidence_relation_classifier.productpulse_ft.export_mlx_v3 import (  # noqa: E402
    _balanced_replay,
    _round_robin,
)
from experiments.evidence_relation_classifier.productpulse_ft.hardcase_builder import (  # noqa: E402
    build as build_hardcases,
)
from experiments.evidence_relation_classifier.productpulse_ft.metrics import (  # noqa: E402
    classification_report,
)
from experiments.evidence_relation_classifier.productpulse_ft.remediation2_builder import (  # noqa: E402
    build as build_remediation2,
)
from experiments.evidence_relation_classifier.productpulse_ft.remediation_builder import (  # noqa: E402
    build as build_remediation,
)
from experiments.evidence_relation_classifier.productpulse_ft.rule_baseline import (  # noqa: E402
    classify,
)
from experiments.evidence_relation_classifier.productpulse_ft.schema import (  # noqa: E402
    model_input,
    prompt_messages,
)


def test_pp_ft_splits_are_family_isolated_and_balanced() -> None:
    outputs = build()
    assert {split: len(rows) for split, rows in outputs.items()} == {
        "train": 768,
        "dev": 192,
        "test": 288,
        "integration": 144,
    }
    owners: dict[str, str] = {}
    template_owners: dict[str, str] = {}
    for split, rows in outputs.items():
        assert Counter(row["label"] for row in rows) == {
            "support": len(rows) // 4,
            "contradict": len(rows) // 4,
            "scope_gap": len(rows) // 4,
            "irrelevant": len(rows) // 4,
        }
        for row in rows:
            family = row["scenario_family_id"]
            assert family not in owners or owners[family] == split
            owners[family] = split
            template_id = row["surface_template_id"]
            assert template_id not in template_owners or template_owners[template_id] == split
            template_owners[template_id] = split


def test_model_input_excludes_golden_fields() -> None:
    row = build()["train"][0]
    payload = model_input(row)
    assert "label" not in payload
    assert "rationale_code" not in payload
    assert set(payload) == {"hypothesis", "evidence", "allowed_labels"}


def test_boundary_prompt_defines_relation_not_sentiment() -> None:
    row = build()["train"][0]
    messages = prompt_messages(row, profile="boundary-v2")
    assert "failure observed at the mechanism" in messages[0]["content"]
    assert "Do not classify from positive or negative wording alone" in messages[0]["content"]


def test_rule_baseline_emits_valid_predictions_and_metrics() -> None:
    rows = build()["test"]
    predictions = [
        {"sample_id": row["sample_id"], "label": classify(row)[0], "latency_ms": 0.1}
        for row in rows
    ]
    report = classification_report(rows, predictions)
    assert report["sample_count"] == 288
    assert report["coverage"] == 1.0
    assert 0.0 < report["macro_f1"] <= 1.0
    assert report["per_class"]["scope_gap"]["recall"] == 1.0


def test_abstentions_reduce_recall_and_structured_validity() -> None:
    rows = build()["dev"][:4]
    predictions = [
        {
            "sample_id": row["sample_id"],
            "label": "abstain",
            "structured_output_valid": False,
        }
        for row in rows
    ]
    report = classification_report(rows, predictions)
    assert report["coverage"] == 0.0
    assert report["structured_output_valid_rate"] == 0.0
    assert report["macro_f1"] == 0.0


def test_pp_ft_d2_hardcases_are_balanced_and_family_isolated() -> None:
    base = build()
    hard = build_hardcases()
    assert {split: len(rows) for split, rows in hard.items()} == {
        "hard_train": 256,
        "hard_dev": 96,
    }
    base_families = {
        row["scenario_family_id"] for rows in base.values() for row in rows
    }
    owners: dict[str, str] = {}
    for split, rows in hard.items():
        assert Counter(row["label"] for row in rows) == {
            "support": len(rows) // 4,
            "contradict": len(rows) // 4,
            "scope_gap": len(rows) // 4,
            "irrelevant": len(rows) // 4,
        }
        for row in rows:
            family = row["scenario_family_id"]
            assert family not in base_families
            assert family not in owners or owners[family] == split
            owners[family] = split


def test_pp_ft_d3_curriculum_is_balanced_and_interleaved() -> None:
    base = build()["train"]
    hard = build_hardcases()["hard_train"]
    replay = _balanced_replay(base, per_label=64)
    curriculum = _round_robin(replay, hard)
    assert len(curriculum) == 512
    assert Counter(row["label"] for row in curriculum) == {
        "support": 128,
        "contradict": 128,
        "scope_gap": 128,
        "irrelevant": 128,
    }
    assert curriculum[0]["dataset_id"] == "PP-FT-D"
    assert curriculum[1]["dataset_id"] == "PP-FT-D2"


def test_pp_ft_d4_remediation_is_train_only_and_targeted() -> None:
    rows = build_remediation()
    assert len(rows) == 128
    assert len({row["scenario_family_id"] for row in rows}) == 32
    assert Counter(row["label"] for row in rows) == {
        "support": 64,
        "contradict": 64,
    }
    assert {row["split"] for row in rows} == {"remediation_train"}
    assert {row["dataset_id"] for row in rows} == {"PP-FT-D4"}


def test_pp_ft_d5_remediation_is_train_only_and_targeted() -> None:
    rows = build_remediation2()
    assert len(rows) == 128
    assert len({row["scenario_family_id"] for row in rows}) == 32
    assert Counter(row["label"] for row in rows) == {
        "contradict": 64,
        "irrelevant": 64,
    }
    assert {row["split"] for row in rows} == {"remediation2_train"}
    assert {row["dataset_id"] for row in rows} == {"PP-FT-D5"}
