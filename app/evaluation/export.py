from __future__ import annotations

from pathlib import Path
from typing import List

from pydantic import BaseModel, Field

from app.baseline.budget import RunBudget
from app.evaluation.scoring import DeterministicBaselineScore
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import SourceType


class BaselineEvaluationRecord(BaseModel):
    run_id: str
    approach: str = "single_agent"
    model_name: str
    prompt_version: str
    data_snapshot_version: str
    selected_sources: List[SourceType]
    used_steps: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    estimated_cost_usd: str
    latency_ms: int = Field(ge=0)
    budget: dict
    report: DiagnosisReport
    deterministic_score: DeterministicBaselineScore

    @classmethod
    def budget_payload(cls, budget: RunBudget) -> dict:
        return {
            "max_steps": budget.max_steps,
            "max_input_tokens": budget.max_input_tokens,
            "max_output_tokens": budget.max_output_tokens,
            "max_cost_usd": str(budget.max_cost_usd),
            "timeout_seconds": budget.timeout_seconds,
        }


def export_baseline_record(record: BaselineEvaluationRecord, path: Path) -> None:
    if path.suffix != ".json":
        raise ValueError("Baseline evaluation export path must end with .json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
