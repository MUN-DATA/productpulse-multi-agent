import json
from pathlib import Path

from app.evaluation.holdout2 import load_holdout2_manifest
from app.evaluation.holdout2_scoring import (
    Holdout2RunRecord,
    summarize_holdout2_records,
)

RECORDS = Path("artifacts/evaluation/holdout-v0.2/mock-preflight.jsonl")
SUMMARY = Path("artifacts/evaluation/holdout-v0.2/mock-preflight-summary.json")


def test_holdout2_mock_preserves_all_216_scheduled_runs_without_model_calls() -> None:
    records = [
        Holdout2RunRecord.model_validate_json(line)
        for line in RECORDS.read_text(encoding="utf-8").splitlines()
    ]
    manifest = load_holdout2_manifest(Path("evaluation/suites/holdout-v0.2.json"))
    stored = json.loads(SUMMARY.read_text(encoding="utf-8"))

    assert len(records) == stored["workflow_case_runs"] == 216
    assert {record.repetition for record in records} == {1, 2, 3}
    assert sum(record.model_call_count for record in records) == 0
    assert sum(record.professional_agent_call_count for record in records) == 324
    assert sum(record.tool_call_count for record in records) == 648
    assert len(summarize_holdout2_records(records, manifest.cases)) == 2
