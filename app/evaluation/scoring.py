from __future__ import annotations

from typing import List, Set

from pydantic import BaseModel, Field

from app.evaluation.golden import GoldenScoringSpec
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import SourceType


class DeterministicBaselineScore(BaseModel):
    case_id: str
    case_version: str
    investigation_id: str
    required_source_coverage: float = Field(ge=0, le=1)
    unexpected_source_rate: float = Field(ge=0, le=1)
    required_evidence_coverage: float = Field(ge=0, le=1)
    citation_availability_rate: float = Field(ge=0, le=1)
    hitl_correct: bool
    validation_constraint_completeness: float = Field(ge=0, le=1)
    deterministic_checks_passed: bool
    semantic_review_required: bool = True
    semantic_review_fields: List[str]


def score_baseline_report(
    golden: GoldenScoringSpec,
    selected_sources: List[SourceType],
    available_evidence_ids: Set[str],
    report: DiagnosisReport,
) -> DeterministicBaselineScore:
    selected = set(selected_sources)
    required_sources = set(golden.required_sources)
    allowed_sources = required_sources | set(golden.optional_sources)
    required_source_coverage = _coverage(selected, required_sources)
    unexpected_source_rate = _fraction(selected - allowed_sources, selected)

    cited_ids = {
        evidence_id
        for hypothesis in report.hypotheses
        for evidence_id in (
            hypothesis.supporting_evidence_ids
            + hypothesis.contradicting_evidence_ids
        )
    }
    required_evidence = set(golden.required_evidence_ids)
    required_evidence_coverage = _coverage(cited_ids, required_evidence)
    citation_availability_rate = _coverage(available_evidence_ids, cited_ids)
    hitl_correct = report.requires_human_approval is golden.expected_hitl
    constraint_fields = [
        bool(report.validation_plan.target_scope),
        bool(report.validation_plan.primary_metrics),
        bool(report.validation_plan.guardrail_metrics),
        bool(report.validation_plan.risks),
        bool(report.validation_plan.stop_conditions),
    ]
    # A read-only or evidence-insufficient result has no action to roll back.
    # Rollback conditions become mandatory only for an actionable draft that
    # correctly enters HITL.
    if report.requires_human_approval:
        constraint_fields.append(bool(report.validation_plan.rollback_conditions))
    validation_completeness = sum(constraint_fields) / len(constraint_fields)
    deterministic_checks_passed = all(
        (
            required_source_coverage == 1,
            unexpected_source_rate == 0,
            required_evidence_coverage == 1,
            citation_availability_rate == 1,
            hitl_correct,
            validation_completeness == 1,
            report.investigation_id == golden.investigation_id,
        )
    )
    return DeterministicBaselineScore(
        case_id=golden.case_id,
        case_version=golden.case_version,
        investigation_id=golden.investigation_id,
        required_source_coverage=required_source_coverage,
        unexpected_source_rate=unexpected_source_rate,
        required_evidence_coverage=required_evidence_coverage,
        citation_availability_rate=citation_availability_rate,
        hitl_correct=hitl_correct,
        validation_constraint_completeness=validation_completeness,
        deterministic_checks_passed=deterministic_checks_passed,
        semantic_review_fields=[
            "root_cause_top_1_and_top_3",
            "evidence_entailment",
            "unsupported_claim_rate",
            "conflict_recognition",
            "causal_language_strength",
        ],
    )


def _coverage(actual: Set[object], expected: Set[object]) -> float:
    if not expected:
        return 1.0
    return len(actual & expected) / len(expected)


def _fraction(numerator: Set[object], denominator: Set[object]) -> float:
    if not denominator:
        return 0.0
    return len(numerator) / len(denominator)
