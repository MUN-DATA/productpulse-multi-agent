import copy
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.analytics.claim_facts import (  # noqa: E402
    absence_fact,
    order_fact,
    rate_fact,
    semantic_payload,
)
from app.tools.behavior import BehaviorTool  # noqa: E402
from experiments.evidence_relation_classifier import v2_expanded_batch as batch  # noqa: E402
from experiments.evidence_relation_classifier.v3_boundary import decide  # noqa: E402


def test_adapter_accepts_actual_behavior_tool_contract_without_role_hints():
    class Repository:
        def list_for_investigation(self, _):
            from app.analytics.metrics import compare_rates

            values = compare_rates(70, 100, 90, 100)
            now = datetime(2026, 1, 1, tzinfo=timezone.utc)
            return [
                {
                    "numerator": 70,
                    "denominator": 100,
                    "comparison_numerator": 90,
                    "comparison_denominator": 100,
                    "metric_value": values.observed,
                    "comparison_value": values.comparison,
                    "delta_absolute": values.delta_absolute,
                    "delta_relative": values.delta_relative,
                    "analysis_kind": "metric",
                    "metric_key": "activation",
                    "observation_id": "source-1",
                    "observed_start": now,
                    "observed_end": now,
                    "collected_at": now,
                    "segment": {"cohort": "new"},
                    "data_snapshot_version": "synthetic",
                    "numerator_event": "success",
                    "comparison_numerator_event": "success",
                    "denominator_event": "attempt",
                    "limitations": ["not a model hint"],
                }
            ]

    evidence = BehaviorTool(Repository()).investigate("synthetic-task")[0]
    payload = semantic_payload(evidence)
    assert payload["source_record_ids"] == ["source-1"]
    assert "limitations" not in payload and "evidence_kind" not in payload
    assert rate_fact(evidence, 70, 100).value == "70.00000000"
    with pytest.raises(ValueError):
        rate_fact(evidence, 10, 0)
    with pytest.raises(ValueError):
        rate_fact(evidence, True, 100)
    now = evidence.observed_end
    assert order_fact(evidence, now, now, False).value == "unknown"
    assert order_fact(evidence, now, now, True).value == "simultaneous"
    assert absence_fact(evidence, 0, now, 60, True).value == "collection_not_finalized"
    assert absence_fact(evidence, 0, now, 0, True).value == "no_events_in_finalized_window"
    with pytest.raises(ValueError):
        order_fact(evidence, now, now, "false")
    with pytest.raises(ValueError):
        absence_fact(evidence, 0, now, 0, "false")
    with pytest.raises(ValueError):
        absence_fact(evidence, 0, now, float("nan"), True)


def test_boundary_is_id_and_gold_independent_and_handles_target_segment():
    row = next(r for _, r in batch.runtime_rows() if r["sample_id"] == "PP-FT2-D-F11-P1")
    assert decide(row)["label"] == "supported"
    renamed = copy.deepcopy(row)
    renamed["sample_id"] = "different-id"
    assert decide(renamed) == decide(row)
    renamed["evidence"]["text"] = renamed["evidence"]["text"].replace(
        "70 successes", "90 successes"
    )
    assert decide(renamed)["label"] == "refuted"


def test_missing_denominator_and_unfinalized_collection():
    rows = {r["sample_id"]: r for _, r in batch.runtime_rows()}
    assert decide(rows["PP-FT2-D-F04-P3"])["label"] == "insufficient"
    assert decide(rows["PP-FT2-D-F12-P3"])["label"] == "insufficient"
    row = copy.deepcopy(rows["PP-FT2-D-F12-P1"])
    row["evidence"]["text"] = row["evidence"]["text"].replace("30 minutes after", "2 minutes after")
    assert decide(row)["label"] == "insufficient"
