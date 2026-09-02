from __future__ import annotations

from decimal import Decimal

import pytest

from app.baseline.budget import RunBudget
from app.evaluation.export import BaselineEvaluationRecord
from app.evaluation.phase5 import (
    EvaluationApproach,
    FrozenRunBudget,
    Phase5EvaluationContract,
    RetryContract,
    assert_fair_agent_comparison,
    diagnosis_schema_sha256,
    summarize_records,
)
from app.evaluation.scoring import DeterministicBaselineScore
from app.models.diagnosis import (
    ConfidenceLevel,
    DiagnosisReport,
    RootCauseHypothesis,
    ScopeDimension,
    ValidationPlan,
)
from app.models.evidence import SourceType


def make_contract(approach: EvaluationApproach) -> Phase5EvaluationContract:
    return Phase5EvaluationContract(
        approach=approach,
        model_name="gpt-test-sol",
        reasoning_effort="low",
        tool_contract_version="evidence-tools-v0.1",
        output_schema_sha256=diagnosis_schema_sha256(),
        case_ids=["PP-G-001", "PP-G-002"],
        data_snapshot_versions={
            "PP-G-001": "snapshot-001",
            "PP-G-002": "snapshot-002",
        },
        run_budget=FrozenRunBudget.from_budget(RunBudget()),
        retry=RetryContract(max_attempts=2, backoff_seconds=0.5),
        tools_enabled=True,
        internal_data_enabled=True,
        reviewer_enabled=approach == EvaluationApproach.multi_agent,
    )


def make_record(case_id: str, *, latency_ms: int, passed: bool) -> BaselineEvaluationRecord:
    investigation_id = f"investigation:{case_id.lower()}"
    scope = [ScopeDimension(name="platform", values=["android"])]
    score = DeterministicBaselineScore(
        case_id=case_id,
        case_version="0.1",
        investigation_id=investigation_id,
        required_source_coverage=1 if passed else 0.5,
        unexpected_source_rate=0,
        required_evidence_coverage=1 if passed else 0.5,
        citation_availability_rate=1,
        hitl_correct=passed,
        validation_constraint_completeness=1,
        deterministic_checks_passed=passed,
        semantic_review_fields=["root_cause_top_1_and_top_3"],
    )
    return BaselineEvaluationRecord(
        run_id=f"multi-agent:{case_id}",
        approach="multi_agent",
        model_name="gpt-test-sol",
        prompt_version="multi-agent-reviewer-v0.2",
        data_snapshot_version=f"snapshot-{case_id}",
        selected_sources=[SourceType.behavior],
        used_steps=1,
        input_tokens=100,
        output_tokens=50,
        estimated_cost_usd=str(Decimal("0.01")),
        latency_ms=latency_ms,
        budget=BaselineEvaluationRecord.budget_payload(RunBudget()),
        report=DiagnosisReport(
            investigation_id=investigation_id,
            anomaly_summary="Synthetic anomaly.",
            affected_scope=scope,
            hypotheses=[
                RootCauseHypothesis(
                    hypothesis_id="H1",
                    statement="A supported hypothesis pending validation.",
                    confidence=ConfidenceLevel.medium,
                    supporting_evidence_ids=["behavior:1"],
                    contradicting_evidence_ids=[],
                    information_gaps=["Causality remains unverified."],
                )
            ],
            known_facts=["A metric changed."],
            unknowns=["Causality remains unverified."],
            validation_plan=ValidationPlan(
                recommended_action="Validate safely.",
                target_scope=scope,
                primary_metrics=["conversion"],
                guardrail_metrics=["errors"],
                risks=["Regression"],
                stop_conditions=["Metric deteriorates"],
                rollback_conditions=["Guardrail deteriorates"],
            ),
            requires_human_approval=True,
        ),
        deterministic_score=score,
    )


def test_fair_agent_contract_accepts_only_reviewer_difference() -> None:
    assert_fair_agent_comparison(
        [
            make_contract(EvaluationApproach.single_agent),
            make_contract(EvaluationApproach.multi_agent),
            make_contract(EvaluationApproach.no_reviewer),
        ]
    )


def test_fair_agent_contract_rejects_model_or_budget_advantage() -> None:
    single = make_contract(EvaluationApproach.single_agent)
    multi = make_contract(EvaluationApproach.multi_agent).model_copy(
        update={"model_name": "better-model"}
    )
    no_reviewer = make_contract(EvaluationApproach.no_reviewer)

    with pytest.raises(ValueError, match="model_name"):
        assert_fair_agent_comparison([single, multi, no_reviewer])


def test_direct_llm_contract_forbids_tools_and_internal_data() -> None:
    with pytest.raises(ValueError, match="Direct LLM"):
        Phase5EvaluationContract(
            approach=EvaluationApproach.direct_llm,
            model_name="gpt-test-sol",
            reasoning_effort="low",
            tool_contract_version="none",
            output_schema_sha256=diagnosis_schema_sha256(),
            case_ids=["PP-G-001"],
            data_snapshot_versions={"PP-G-001": "public-task-only"},
            run_budget=FrozenRunBudget.from_budget(RunBudget()),
            retry=RetryContract(max_attempts=2, backoff_seconds=0.5),
            tools_enabled=True,
            internal_data_enabled=False,
            reviewer_enabled=False,
        )


def test_phase5_summary_reports_quality_cost_and_latency() -> None:
    summary = summarize_records(
        EvaluationApproach.multi_agent,
        [
            make_record("PP-G-001", latency_ms=100, passed=True),
            make_record("PP-G-002", latency_ms=300, passed=False),
        ],
    )

    assert summary.case_count == 2
    assert summary.deterministic_pass_rate == 0.5
    assert summary.mean_required_source_coverage == 0.75
    assert summary.mean_required_evidence_coverage == 0.75
    assert summary.hitl_accuracy == 0.5
    assert summary.total_cost_usd == "0.02"
    assert summary.p50_latency_ms == 100
    assert summary.p95_latency_ms == 300
    assert summary.total_input_tokens == 200
    assert summary.total_output_tokens == 100


def test_phase5_summary_rejects_mislabeled_approach() -> None:
    record = make_record("PP-G-001", latency_ms=100, passed=True)
    with pytest.raises(ValueError, match="different approach"):
        summarize_records(EvaluationApproach.single_agent, [record])
