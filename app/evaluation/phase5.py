from __future__ import annotations

import hashlib
import json
import math
from decimal import Decimal
from enum import Enum
from typing import Dict, Iterable, List

from pydantic import Field, model_validator

from app.baseline.budget import RunBudget
from app.evaluation.export import BaselineEvaluationRecord
from app.models.diagnosis import DiagnosisReport, StrictModel

PHASE5_PROTOCOL_VERSION = "phase5-core-v0.1"
PHASE5_CORE_CASES = tuple(f"PP-G-{index:03d}" for index in range(1, 6))
PHASE5_TOOL_CONTRACT_VERSION = "evidence-tools-v0.1"


class EvaluationApproach(str, Enum):
    direct_llm = "direct_llm"
    single_agent = "single_agent"
    multi_agent = "multi_agent"
    no_reviewer = "no_reviewer"


class FrozenRunBudget(StrictModel):
    max_steps: int = Field(gt=0)
    max_input_tokens: int = Field(ge=0)
    max_output_tokens: int = Field(ge=0)
    max_cost_usd: str
    timeout_seconds: float = Field(gt=0)

    @classmethod
    def from_budget(cls, budget: RunBudget) -> "FrozenRunBudget":
        return cls(**BaselineEvaluationRecord.budget_payload(budget))


class RetryContract(StrictModel):
    max_attempts: int = Field(gt=0)
    backoff_seconds: float = Field(ge=0)


class Phase5EvaluationContract(StrictModel):
    protocol_version: str = PHASE5_PROTOCOL_VERSION
    approach: EvaluationApproach
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    tool_contract_version: str
    output_schema_sha256: str = Field(min_length=64, max_length=64)
    case_ids: List[str] = Field(min_length=1)
    data_snapshot_versions: Dict[str, str]
    run_budget: FrozenRunBudget
    retry: RetryContract
    tools_enabled: bool
    internal_data_enabled: bool
    reviewer_enabled: bool

    @model_validator(mode="after")
    def enforce_approach_boundaries(self) -> "Phase5EvaluationContract":
        if set(self.case_ids) != set(self.data_snapshot_versions):
            raise ValueError("every case must have exactly one frozen data snapshot")
        if self.approach == EvaluationApproach.direct_llm:
            if self.tools_enabled or self.internal_data_enabled or self.reviewer_enabled:
                raise ValueError("Direct LLM must not use tools, internal data, or Reviewer")
        else:
            if not self.tools_enabled or not self.internal_data_enabled:
                raise ValueError("fair Agent comparisons require identical tools and internal data")
            expected_reviewer = self.approach == EvaluationApproach.multi_agent
            if self.reviewer_enabled is not expected_reviewer:
                raise ValueError("Reviewer is enabled only for the full Multi-Agent approach")
        return self


class Phase5ApproachSummary(StrictModel):
    approach: EvaluationApproach
    case_count: int = Field(ge=0)
    deterministic_pass_rate: float = Field(ge=0, le=1)
    mean_required_source_coverage: float = Field(ge=0, le=1)
    mean_required_evidence_coverage: float = Field(ge=0, le=1)
    hitl_accuracy: float = Field(ge=0, le=1)
    total_cost_usd: str
    p50_latency_ms: int = Field(ge=0)
    p95_latency_ms: int = Field(ge=0)
    total_input_tokens: int = Field(ge=0)
    total_output_tokens: int = Field(ge=0)


def diagnosis_schema_sha256() -> str:
    payload = json.dumps(
        DiagnosisReport.model_json_schema(),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def assert_fair_agent_comparison(
    contracts: Iterable[Phase5EvaluationContract],
) -> None:
    by_approach = {contract.approach: contract for contract in contracts}
    required = {
        EvaluationApproach.single_agent,
        EvaluationApproach.multi_agent,
        EvaluationApproach.no_reviewer,
    }
    if set(by_approach) != required:
        missing = sorted(item.value for item in required - set(by_approach))
        extra = sorted(item.value for item in set(by_approach) - required)
        raise ValueError(
            "fair comparison requires three Agent approaches; "
            f"missing={missing}, extra={extra}"
        )

    reference = by_approach[EvaluationApproach.single_agent]
    fairness_fields = (
        "protocol_version",
        "model_name",
        "reasoning_effort",
        "tool_contract_version",
        "output_schema_sha256",
        "case_ids",
        "data_snapshot_versions",
        "run_budget",
        "retry",
        "tools_enabled",
        "internal_data_enabled",
    )
    for approach in (
        EvaluationApproach.multi_agent,
        EvaluationApproach.no_reviewer,
    ):
        candidate = by_approach[approach]
        mismatches = [
            field
            for field in fairness_fields
            if getattr(candidate, field) != getattr(reference, field)
        ]
        if mismatches:
            raise ValueError(
                f"{approach.value} violates frozen fairness fields: {mismatches}"
            )


def summarize_records(
    approach: EvaluationApproach,
    records: Iterable[BaselineEvaluationRecord],
) -> Phase5ApproachSummary:
    items = list(records)
    if not items:
        return Phase5ApproachSummary(
            approach=approach,
            case_count=0,
            deterministic_pass_rate=0,
            mean_required_source_coverage=0,
            mean_required_evidence_coverage=0,
            hitl_accuracy=0,
            total_cost_usd="0",
            p50_latency_ms=0,
            p95_latency_ms=0,
            total_input_tokens=0,
            total_output_tokens=0,
        )
    wrong = [item.run_id for item in items if item.approach != approach.value]
    if wrong:
        raise ValueError(f"records contain a different approach: {wrong}")

    count = len(items)
    latencies = sorted(item.latency_ms for item in items)
    scores = [item.deterministic_score for item in items]
    return Phase5ApproachSummary(
        approach=approach,
        case_count=count,
        deterministic_pass_rate=sum(item.deterministic_checks_passed for item in scores)
        / count,
        mean_required_source_coverage=sum(item.required_source_coverage for item in scores)
        / count,
        mean_required_evidence_coverage=sum(
            item.required_evidence_coverage for item in scores
        )
        / count,
        hitl_accuracy=sum(item.hitl_correct for item in scores) / count,
        total_cost_usd=str(sum(Decimal(item.estimated_cost_usd) for item in items)),
        p50_latency_ms=_nearest_rank(latencies, 0.50),
        p95_latency_ms=_nearest_rank(latencies, 0.95),
        total_input_tokens=sum(item.input_tokens for item in items),
        total_output_tokens=sum(item.output_tokens for item in items),
    )


def _nearest_rank(sorted_values: List[int], percentile: float) -> int:
    if not sorted_values:
        return 0
    rank = max(1, math.ceil(percentile * len(sorted_values)))
    return sorted_values[rank - 1]
