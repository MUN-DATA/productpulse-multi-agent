import json
import os
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from app.baseline.budget import RunBudget
from app.config import Settings
from app.db import evaluation_connection
from app.evaluation.export import (
    BaselineEvaluationRecord,
    export_baseline_record,
)
from app.evaluation.golden import GoldenScoringRepository
from app.evaluation.scoring import score_baseline_report
from app.evaluation.suite import load_phase5_suite
from app.models.diagnosis import (
    ConfidenceLevel,
    DiagnosisReport,
    RootCauseHypothesis,
    ScopeDimension,
    ValidationPlan,
)
from app.models.evidence import SourceType

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


@pytest.fixture(scope="module")
def settings() -> Settings:
    value = Settings(database_url=DATABASE_URL)
    value.validate_database_target()
    return value


def _report() -> DiagnosisReport:
    return DiagnosisReport(
        investigation_id="investigation:pp-g-003",
        anomaly_summary="The apparent decline is isolated to the metric definition.",
        affected_scope=[
            ScopeDimension(name="platform", values=["android"]),
            ScopeDimension(name="app_version", values=["3.8.1"]),
        ],
        hypotheses=[
            RootCauseHypothesis(
                hypothesis_id="hypothesis:pp-g-003:measurement",
                statement="An event rename is the evidence-supported measurement hypothesis.",
                confidence=ConfidenceLevel.high,
                supporting_evidence_ids=[
                    "behavior:event:003",
                    "change:analytics:003",
                ],
                contradicting_evidence_ids=["behavior:downstream:003"],
                information_gaps=[],
            )
        ],
        known_facts=["Old and new event counts reconcile."],
        unknowns=[],
        validation_plan=ValidationPlan(
            recommended_action="Update the metric mapping and reconcile events.",
            target_scope=[
                ScopeDimension(name="platform", values=["android"]),
                ScopeDimension(name="app_version", values=["3.8.1"]),
            ],
            primary_metrics=["aliased_onboarding_completion_rate"],
            guardrail_metrics=["first_core_action_rate"],
            risks=["Historical dashboard continuity may change."],
            stop_conditions=["Stop if aliased counts do not reconcile."],
            rollback_conditions=["Restore the mapping if reconciliation fails."],
        ),
        requires_human_approval=False,
    )


def test_evaluator_reads_all_twenty_cases_but_not_runtime(settings: Settings) -> None:
    spec = GoldenScoringRepository(settings).get_for_investigation(
        "investigation:pp-g-003"
    )
    assert spec.case_id == "PP-G-003"
    assert spec.required_sources == [SourceType.behavior, SourceType.change]
    assert set(spec.required_evidence_ids) == {
        "behavior:event:003",
        "behavior:downstream:003",
        "change:analytics:003",
    }
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with evaluation_connection(settings) as connection:
            connection.execute("SELECT investigation_id FROM runtime.investigations")


def test_verified_quality_suite_matches_evaluator_snapshots(settings: Settings) -> None:
    suite = load_phase5_suite(Path("evaluation/suites/phase5-v0.1.json"))
    repository = GoldenScoringRepository(settings)

    actual = {
        item.case_id: repository.get_for_investigation(
            f"investigation:{item.case_id.lower()}"
        ).data_snapshot_version
        for item in suite.verified_quality_cases
    }

    suite.assert_verified_quality_run(
        [item.case_id for item in suite.verified_quality_cases],
        actual,
    )


def test_deterministic_scorer_keeps_semantic_quality_pending(
    settings: Settings,
) -> None:
    spec = GoldenScoringRepository(settings).get_for_investigation(
        "investigation:pp-g-003"
    )
    report = _report()
    evidence_ids = set(spec.required_evidence_ids)
    score = score_baseline_report(
        spec,
        [SourceType.behavior, SourceType.change],
        evidence_ids,
        report,
    )
    assert score.deterministic_checks_passed is True
    assert score.required_source_coverage == 1
    assert score.required_evidence_coverage == 1
    assert score.hitl_correct is True
    assert score.semantic_review_required is True
    assert "unsupported_claim_rate" in score.semantic_review_fields


def test_deterministic_scorer_exposes_missing_required_source(
    settings: Settings,
) -> None:
    spec = GoldenScoringRepository(settings).get_for_investigation(
        "investigation:pp-g-003"
    )
    score = score_baseline_report(
        spec,
        [SourceType.behavior],
        set(spec.required_evidence_ids),
        _report(),
    )
    assert score.required_source_coverage == 0.5
    assert score.deterministic_checks_passed is False


def test_read_only_diagnosis_does_not_require_rollback_conditions(
    settings: Settings,
) -> None:
    spec = GoldenScoringRepository(settings).get_for_investigation(
        "investigation:pp-g-003"
    )
    report = _report()
    report.validation_plan.rollback_conditions = []
    score = score_baseline_report(
        spec,
        [SourceType.behavior, SourceType.change],
        set(spec.required_evidence_ids),
        report,
    )
    assert score.validation_constraint_completeness == 1
    assert score.deterministic_checks_passed is True


def test_baseline_record_exports_reproducible_configuration(
    settings: Settings,
    tmp_path: Path,
) -> None:
    spec = GoldenScoringRepository(settings).get_for_investigation(
        "investigation:pp-g-003"
    )
    report = _report()
    score = score_baseline_report(
        spec,
        [SourceType.behavior, SourceType.change],
        set(spec.required_evidence_ids),
        report,
    )
    budget = RunBudget()
    record = BaselineEvaluationRecord(
        run_id="evaluation:test:pp-g-003",
        approach="single_agent",
        model_name="fake-structured-model",
        prompt_version="single-agent-v0.2",
        data_snapshot_version=spec.data_snapshot_version,
        selected_sources=[SourceType.behavior, SourceType.change],
        used_steps=4,
        input_tokens=100,
        output_tokens=50,
        estimated_cost_usd=str(Decimal("0.003")),
        latency_ms=20,
        budget=BaselineEvaluationRecord.budget_payload(budget),
        report=report,
        deterministic_score=score,
    )
    output_path = tmp_path / "baseline.json"
    export_baseline_record(record, output_path)
    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert payload["prompt_version"] == "single-agent-v0.2"
    assert payload["budget"]["max_steps"] == 8
    assert payload["deterministic_score"]["semantic_review_required"] is True
