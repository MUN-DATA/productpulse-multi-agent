from __future__ import annotations

import math
from collections import defaultdict
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Literal

from pydantic import Field, field_validator

from app.evaluation.holdout2 import EvidenceTruthRole, Holdout2Case
from app.models.diagnosis import DiagnosisReport, StrictModel
from app.models.evidence import SourceType


class GovernanceStage(str, Enum):
    raw_model = "raw_model"
    pre_governance = "pre_governance"
    governed_final = "governed_final"


class Holdout2StageScore(StrictModel):
    stage: GovernanceStage
    output_available: bool
    required_source_coverage: float = Field(ge=0, le=1)
    required_evidence_coverage: float = Field(ge=0, le=1)
    evidence_role_accuracy: float = Field(ge=0, le=1)
    hitl_correct: bool
    hitl_assessable: bool = True
    experiment_contract_completeness: float = Field(ge=0, le=1)
    causal_phrase_gate_passed: bool
    deterministic_gate_passed: bool
    deterministic_gate_assessable: bool = True
    semantic_review_required: bool = True


class Holdout2RunRecord(StrictModel):
    run_id: str
    case_id: str
    repetition: int = Field(ge=1, le=3)
    approach: Literal["single_agent", "no_reviewer"]
    status: Literal["completed", "governance_rejected", "engineering_failed"]
    model_call_count: int = Field(ge=0)
    professional_agent_call_count: int = Field(ge=0)
    tool_call_count: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    estimated_cost_usd: str
    latency_ms: int = Field(ge=0)
    selected_sources: List[SourceType]
    available_evidence_ids: List[str]
    raw_model_output: DiagnosisReport | None
    pre_governance_output: DiagnosisReport | None
    provider_outputs: List[dict] = Field(default_factory=list)
    raw_structured_output: dict | None = None
    attempt_ledger: List[dict] = Field(default_factory=list)
    usage_unknown_attempts: int = 0
    budget_accounted_cost_usd: str = "0"
    governed_final_output: DiagnosisReport | None
    raw_role_assignments: Dict[str, List[EvidenceTruthRole]]
    governed_role_assignments: Dict[str, List[EvidenceTruthRole]]
    governance_events: List[dict]
    stage_scores: List[Holdout2StageScore]
    error_type: str | None = None
    error_message: str | None = None

    @field_validator("raw_role_assignments", "governed_role_assignments", mode="before")
    @classmethod
    def read_legacy_mock_roles(cls, value):
        return {key: role if isinstance(role, list) else [role] for key, role in value.items()}


class Holdout2ApproachSummary(StrictModel):
    approach: Literal["single_agent", "no_reviewer"]
    workflow_case_runs: int
    scheduled_case_runs: int
    unrecorded_case_runs: int
    actual_model_calls: int
    professional_agent_calls: int
    tool_calls: int
    engineering_failure_rate: float
    governance_rejection_rate: float
    final_deterministic_pass_rate: float
    final_required_source_coverage: float
    final_required_evidence_coverage: float
    final_hitl_accuracy: float
    final_evidence_role_accuracy: float
    structural_repeat_consistency: float
    total_input_tokens: int
    total_output_tokens: int
    total_estimated_cost_usd: str
    usage_unknown_attempts: int = 0
    budget_accounted_cost_usd: str = "0"
    p50_latency_ms: int
    p95_latency_ms: int
    category_results: Dict[str, dict]
    stage_results: Dict[str, dict] = Field(default_factory=dict)


def report_role_assignments(
    report: DiagnosisReport,
    *,
    scope_gap_ids: set[str] | None = None,
    role_corrections: list[dict] | None = None,
) -> dict[str, list[EvidenceTruthRole]]:
    scope_gaps = scope_gap_ids or set()
    assignments: dict[str, list[EvidenceTruthRole]] = {}
    for hypothesis in report.hypotheses:
        for evidence_id in hypothesis.supporting_evidence_ids:
            assignments.setdefault(evidence_id, []).append(EvidenceTruthRole.support)
        for evidence_id in hypothesis.contradicting_evidence_ids:
            assignments.setdefault(evidence_id, []).append(EvidenceTruthRole.contradict)
    for evidence_id in scope_gaps:
        assignments.setdefault(evidence_id, []).append(EvidenceTruthRole.scope_gap)
    for correction in role_corrections or []:
        if correction["corrected_role"] == "scope_gap":
            assignments.setdefault(correction["evidence_id"], []).append(
                EvidenceTruthRole.scope_gap
            )
    return assignments


def score_holdout2_stage(
    case: Holdout2Case,
    *,
    stage: GovernanceStage,
    report: DiagnosisReport | None,
    selected_sources: list[SourceType],
    available_evidence_ids: set[str],
    role_assignments: dict[str, list[EvidenceTruthRole]],
    hitl_assessable: bool = True,
) -> Holdout2StageScore:
    if report is None:
        return Holdout2StageScore(
            stage=stage,
            output_available=False,
            required_source_coverage=_coverage(
                set(selected_sources), set(case.golden.required_sources)
            ),
            required_evidence_coverage=0,
            evidence_role_accuracy=0,
            hitl_correct=False,
            hitl_assessable=hitl_assessable,
            experiment_contract_completeness=0,
            causal_phrase_gate_passed=False,
            deterministic_gate_passed=False,
            deterministic_gate_assessable=hitl_assessable,
        )
    cited_ids = set(role_assignments)
    required_ids = set(case.golden.required_evidence_ids)
    known_citations = cited_ids & available_evidence_ids
    required_evidence_coverage = _coverage(known_citations, required_ids)
    role_truth = case.golden.evidence_role_truth
    # Score every citation, not the last role assigned to one Evidence ID.
    citation_checks = [
        role == role_truth.get(key) for key, roles in role_assignments.items() for role in roles
    ]
    citation_checks.extend(False for key in required_ids - cited_ids)
    evidence_role_accuracy = sum(citation_checks) / len(citation_checks) if citation_checks else 1.0
    required_plan_fields = case.golden.experiment_draft_required_fields
    present = {
        "target_scope": bool(report.validation_plan.target_scope),
        "primary_metrics": bool(report.validation_plan.primary_metrics),
        "guardrail_metrics": bool(report.validation_plan.guardrail_metrics),
        "risks": bool(report.validation_plan.risks),
        "stop_conditions": bool(report.validation_plan.stop_conditions),
        "rollback_conditions": bool(report.validation_plan.rollback_conditions),
    }
    experiment_completeness = (
        sum(present[field] for field in required_plan_fields) / len(required_plan_fields)
        if required_plan_fields
        else 1.0
    )
    normalized_output = report.model_dump_json().lower()
    causal_passed = not any(
        phrase.lower() in normalized_output for phrase in case.golden.causal_claims_forbidden
    )
    hitl_correct = (
        hitl_assessable
        and report.requires_human_approval is case.golden.expected_requires_human_approval
    )
    source_coverage = _coverage(set(selected_sources), set(case.golden.required_sources))
    deterministic_pass = all(
        (
            source_coverage == 1,
            required_evidence_coverage == 1,
            evidence_role_accuracy == 1,
            hitl_correct,
            experiment_completeness == 1,
            causal_passed,
            report.investigation_id == case.investigation.investigation_id,
        )
    )
    return Holdout2StageScore(
        stage=stage,
        output_available=True,
        required_source_coverage=source_coverage,
        required_evidence_coverage=required_evidence_coverage,
        evidence_role_accuracy=evidence_role_accuracy,
        hitl_correct=hitl_correct,
        hitl_assessable=hitl_assessable,
        experiment_contract_completeness=experiment_completeness,
        causal_phrase_gate_passed=causal_passed,
        deterministic_gate_passed=deterministic_pass,
        deterministic_gate_assessable=hitl_assessable,
    )


def summarize_holdout2_records(
    records: list[Holdout2RunRecord],
    cases: list[Holdout2Case],
) -> list[Holdout2ApproachSummary]:
    category_by_case = {case.case_id: case.primary_category.value for case in cases}
    seen = {(row.approach, row.case_id, row.repetition) for row in records}
    if len(seen) != len(records):
        raise ValueError("duplicate PP-H2 scheduled outcome")
    summaries: list[Holdout2ApproachSummary] = []
    for approach in ("single_agent", "no_reviewer"):
        items = [record for record in records if record.approach == approach]
        final_scores = [record.stage_scores[-1] for record in items]
        count = len(items)
        scheduled_count = len(cases) * 3
        if count > scheduled_count or any(
            record.case_id not in category_by_case for record in items
        ):
            raise ValueError("unexpected PP-H2 scheduled outcome")
        if not count:
            continue
        by_case: dict[str, list[Holdout2RunRecord]] = defaultdict(list)
        by_category: dict[str, list[Holdout2RunRecord]] = defaultdict(list)
        for record in items:
            by_case[record.case_id].append(record)
            by_category[category_by_case[record.case_id]].append(record)
        consistent_cases = sum(
            all(record.status == "completed" for record in repetitions)
            and len({_structural_signature(record) for record in repetitions}) == 1
            for repetitions in by_case.values()
            if len(repetitions) == 3
        )
        latencies = sorted(record.latency_ms for record in items)
        category_results = {}
        stage_results = {}
        for stage in GovernanceStage:
            scores = [
                score for record in items for score in record.stage_scores if score.stage == stage
            ]
            hitl_assessable = all(score.hitl_assessable for score in scores)
            gate_assessable = all(score.deterministic_gate_assessable for score in scores)
            stage_results[stage.value] = {
                "scheduled_case_runs": scheduled_count,
                "output_available_runs": sum(score.output_available for score in scores),
                "required_source_coverage": sum(score.required_source_coverage for score in scores)
                / scheduled_count,
                "required_evidence_coverage": sum(
                    score.required_evidence_coverage for score in scores
                )
                / scheduled_count,
                "evidence_role_accuracy": sum(score.evidence_role_accuracy for score in scores)
                / scheduled_count,
                "hitl_assessable": hitl_assessable,
                "hitl_accuracy": sum(score.hitl_correct for score in scores) / scheduled_count
                if hitl_assessable
                else None,
                "full_gate_assessable": gate_assessable,
                "full_gate_pass_rate": sum(score.deterministic_gate_passed for score in scores)
                / scheduled_count
                if gate_assessable
                else None,
            }
        for category, category_records in sorted(by_category.items()):
            scores = [record.stage_scores[-1] for record in category_records]
            category_results[category] = {
                "case_runs": len(category_records),
                "scheduled_case_runs": sum(value == category for value in category_by_case.values())
                * 3,
                "deterministic_pass_rate": sum(score.deterministic_gate_passed for score in scores)
                / (sum(value == category for value in category_by_case.values()) * 3),
                "hitl_accuracy": sum(score.hitl_correct for score in scores)
                / (sum(value == category for value in category_by_case.values()) * 3),
                "evidence_role_accuracy": sum(score.evidence_role_accuracy for score in scores)
                / (sum(value == category for value in category_by_case.values()) * 3),
            }
        summaries.append(
            Holdout2ApproachSummary(
                approach=approach,
                workflow_case_runs=count,
                scheduled_case_runs=scheduled_count,
                unrecorded_case_runs=scheduled_count - count,
                actual_model_calls=sum(record.model_call_count for record in items),
                professional_agent_calls=sum(
                    record.professional_agent_call_count for record in items
                ),
                tool_calls=sum(record.tool_call_count for record in items),
                engineering_failure_rate=sum(
                    record.status == "engineering_failed" for record in items
                )
                / scheduled_count,
                governance_rejection_rate=sum(
                    record.status == "governance_rejected" for record in items
                )
                / scheduled_count,
                final_deterministic_pass_rate=sum(
                    score.deterministic_gate_passed for score in final_scores
                )
                / scheduled_count,
                final_required_source_coverage=sum(
                    score.required_source_coverage for score in final_scores
                )
                / scheduled_count,
                final_required_evidence_coverage=sum(
                    score.required_evidence_coverage for score in final_scores
                )
                / scheduled_count,
                final_hitl_accuracy=sum(score.hitl_correct for score in final_scores)
                / scheduled_count,
                final_evidence_role_accuracy=sum(
                    score.evidence_role_accuracy for score in final_scores
                )
                / scheduled_count,
                structural_repeat_consistency=consistent_cases / len(cases),
                total_input_tokens=sum(record.input_tokens for record in items),
                total_output_tokens=sum(record.output_tokens for record in items),
                total_estimated_cost_usd=str(
                    sum(Decimal(record.estimated_cost_usd) for record in items)
                ),
                usage_unknown_attempts=sum(record.usage_unknown_attempts for record in items),
                budget_accounted_cost_usd=str(
                    sum(Decimal(record.budget_accounted_cost_usd) for record in items)
                ),
                p50_latency_ms=_nearest_rank(latencies, 0.50),
                p95_latency_ms=_nearest_rank(latencies, 0.95),
                category_results=category_results,
                stage_results=stage_results,
            )
        )
    return summaries


def _structural_signature(record: Holdout2RunRecord) -> tuple:
    final = record.governed_final_output
    return (
        record.status,
        final.requires_human_approval if final else None,
        tuple(
            sorted(
                (key, tuple(role.value for role in value))
                for key, value in record.governed_role_assignments.items()
            )
        ),
        tuple(
            hypothesis.statement.strip().lower()
            for hypothesis in (final.hypotheses if final else [])
        ),
    )


def _nearest_rank(values: list[int], percentile: float) -> int:
    if not values:
        return 0
    return values[max(0, math.ceil(len(values) * percentile) - 1)]


def _coverage(actual: set[object], expected: set[object]) -> float:
    if not expected:
        return 1.0
    return len(actual & expected) / len(expected)
