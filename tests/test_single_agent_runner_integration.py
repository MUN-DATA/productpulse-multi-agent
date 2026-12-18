from __future__ import annotations

import os
from decimal import Decimal

import pytest

from app.baseline.budget import BudgetExceededError, RunBudget
from app.baseline.contracts import ModelUsage
from app.baseline.runner import SingleAgentRunner
from app.baseline.scripted import ScriptedResponse, ScriptedSingleAgentModel
from app.baseline.tool_registry import ToolRegistry
from app.config import Settings
from app.models.diagnosis import (
    ConfidenceLevel,
    DiagnosisReport,
    RootCauseHypothesis,
    ScopeDimension,
    ValidationPlan,
)
from app.models.evidence import SourceType
from app.observability.trace import InMemoryTraceRepository
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.investigation import InvestigationRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


@pytest.fixture(scope="module")
def settings() -> Settings:
    value = Settings(database_url=DATABASE_URL)
    value.validate_database_target()
    return value


def _tools(settings: Settings) -> ToolRegistry:
    return ToolRegistry(
        BehaviorTool(BehaviorRepository(settings)),
        FeedbackTool(FeedbackRepository(settings)),
        ChangeTool(ChangeRepository(settings)),
    )


def _report(
    investigation_id: str,
    supporting_ids: list[str],
    contradicting_ids: list[str] | None = None,
    approval: bool = False,
    unknowns: list[str] | None = None,
) -> DiagnosisReport:
    return DiagnosisReport(
        investigation_id=investigation_id,
        anomaly_summary="Offline scripted plumbing validation; not a quality result.",
        affected_scope=[ScopeDimension(name="scope", values=["synthetic-test"])],
        hypotheses=[
            RootCauseHypothesis(
                hypothesis_id="hypothesis:dry-run:1",
                statement="Evidence-linked dry-run hypothesis.",
                confidence=ConfidenceLevel.low,
                supporting_evidence_ids=supporting_ids,
                contradicting_evidence_ids=contradicting_ids or [],
                information_gaps=unknowns or [],
            )
        ],
        known_facts=["All citations were returned by selected tools."],
        unknowns=unknowns or [],
        validation_plan=ValidationPlan(
            recommended_action="Continue with evidence-aware validation.",
            target_scope=[ScopeDimension(name="scope", values=["synthetic-test"])],
            primary_metrics=["primary_metric"],
            guardrail_metrics=["guardrail_metric"],
            risks=["This is an offline scripted test."],
            stop_conditions=["Stop if a guardrail degrades."],
            rollback_conditions=["Rollback if the validation action causes harm."],
        ),
        requires_human_approval=approval,
    )


def _runner(
    settings: Settings,
    investigation_id: str,
    sources: list[SourceType],
    report: DiagnosisReport,
    traces: InMemoryTraceRepository,
    budget: RunBudget | None = None,
) -> SingleAgentRunner:
    model = ScriptedSingleAgentModel(
        {
            investigation_id: ScriptedResponse(
                selected_sources=sources,
                report=report,
                selection_usage=ModelUsage(
                    input_tokens=50,
                    output_tokens=5,
                    estimated_cost_usd=Decimal("0"),
                ),
                diagnosis_usage=ModelUsage(
                    input_tokens=200,
                    output_tokens=80,
                    estimated_cost_usd=Decimal("0"),
                ),
            )
        }
    )
    return SingleAgentRunner(
        InvestigationRepository(settings),
        _tools(settings),
        model,
        traces,
        budget=budget,
        is_dry_run=True,
    )


def test_pp_g_001_dry_run_uses_all_three_sources(settings: Settings) -> None:
    traces = InMemoryTraceRepository()
    runner = _runner(
        settings,
        "investigation:pp-g-001",
        [SourceType.behavior, SourceType.feedback, SourceType.change],
        _report(
            "investigation:pp-g-001",
            ["behavior:segment:001", "feedback:theme:001", "change:flag:001"],
            ["behavior:counter:001"],
            approval=True,
        ),
        traces,
    )
    result = runner.run("investigation:pp-g-001", run_id="dry-run:test:001")
    assert result.used_steps == 5
    assert result.input_tokens == 250
    assert result.output_tokens == 85
    assert traces.runs[result.run_id]["status"] == "completed"
    assert len(traces.steps) == 5


def test_pp_g_002_dry_run_cites_gateway_counter_evidence(settings: Settings) -> None:
    traces = InMemoryTraceRepository()
    runner = _runner(
        settings,
        "investigation:pp-g-002",
        [SourceType.behavior, SourceType.feedback, SourceType.change],
        _report(
            "investigation:pp-g-002",
            [
                "behavior:funnel:002",
                "behavior:segment:002",
                "feedback:theme:002",
                "change:release:002",
            ],
            ["behavior:counter:002"],
            approval=True,
        ),
        traces,
    )
    result = runner.run("investigation:pp-g-002", run_id="dry-run:test:002")
    hypothesis = result.report.hypotheses[0]
    assert "behavior:counter:002" in hypothesis.contradicting_evidence_ids
    assert result.report.requires_human_approval is True


def test_pp_g_003_dry_run_does_not_mechanically_call_feedback(
    settings: Settings,
) -> None:
    traces = InMemoryTraceRepository()
    runner = _runner(
        settings,
        "investigation:pp-g-003",
        [SourceType.behavior, SourceType.change],
        _report(
            "investigation:pp-g-003",
            ["behavior:event:003", "change:analytics:003"],
            ["behavior:downstream:003"],
            approval=False,
        ),
        traces,
    )
    result = runner.run("investigation:pp-g-003", run_id="dry-run:test:003")
    assert result.selected_sources == [SourceType.behavior, SourceType.change]
    assert all(step.step_name != "feedback_tool" for step in traces.steps)
    assert result.report.requires_human_approval is False


def test_pp_g_004_dry_run_preserves_primary_and_secondary_evidence(
    settings: Settings,
) -> None:
    traces = InMemoryTraceRepository()
    runner = _runner(
        settings,
        "investigation:pp-g-004",
        [SourceType.behavior, SourceType.feedback, SourceType.change],
        _report(
            "investigation:pp-g-004",
            [
                "behavior:cohort:004",
                "feedback:theme:004",
                "change:config:004",
                "change:distractor:004",
            ],
            ["behavior:scope:004", "behavior:counter:004"],
            approval=True,
        ),
        traces,
    )
    result = runner.run("investigation:pp-g-004", run_id="dry-run:test:004")
    cited_ids = set(result.report.hypotheses[0].supporting_evidence_ids)
    assert "change:config:004" in cited_ids
    assert "change:distractor:004" in cited_ids
    assert "behavior:counter:004" in set(
        result.report.hypotheses[0].contradicting_evidence_ids
    )
    assert result.report.requires_human_approval is True


def test_single_agent_rejects_counter_evidence_as_positive_support(
    settings: Settings,
) -> None:
    runner = _runner(
        settings,
        "investigation:pp-g-004",
        [SourceType.behavior],
        _report(
            "investigation:pp-g-004",
            ["behavior:counter:004"],
        ),
        InMemoryTraceRepository(),
    )

    with pytest.raises(ValueError, match="cannot be cited as positive support"):
        runner.run(
            "investigation:pp-g-004",
            run_id="dev-counter-evidence-role-regression",
        )


def test_pp_g_005_dry_run_preserves_information_gap(settings: Settings) -> None:
    traces = InMemoryTraceRepository()
    gap = "Missing model/filter exposure and sellable-inventory reconciliation."
    runner = _runner(
        settings,
        "investigation:pp-g-005",
        [SourceType.behavior, SourceType.feedback, SourceType.change],
        _report(
            "investigation:pp-g-005",
            ["behavior:funnel:005", "feedback:theme:005"],
            ["change:model:005", "change:filter:005"],
            approval=False,
            unknowns=[gap],
        ),
        traces,
    )
    result = runner.run("investigation:pp-g-005", run_id="dry-run:test:005")
    assert gap in result.report.unknowns
    assert result.report.requires_human_approval is False


def test_runner_rejects_unavailable_evidence_citation(settings: Settings) -> None:
    traces = InMemoryTraceRepository()
    runner = _runner(
        settings,
        "investigation:pp-g-003",
        [SourceType.behavior, SourceType.change],
        _report("investigation:pp-g-003", ["feedback:not-returned"]),
        traces,
    )
    with pytest.raises(ValueError, match="unavailable evidence"):
        runner.run("investigation:pp-g-003", run_id="dry-run:test:bad-citation")
    assert traces.runs["dry-run:test:bad-citation"]["status"] == "failed"


def test_runner_rejects_hitl_for_diagnose_only(settings: Settings) -> None:
    traces = InMemoryTraceRepository()
    runner = _runner(
        settings,
        "investigation:pp-g-003",
        [SourceType.behavior, SourceType.change],
        _report(
            "investigation:pp-g-003",
            ["behavior:event:003"],
            approval=True,
        ),
        traces,
    )
    with pytest.raises(ValueError, match="diagnose_only"):
        runner.run("investigation:pp-g-003", run_id="dry-run:test:bad-hitl")


def test_runner_stops_when_step_budget_is_exceeded(settings: Settings) -> None:
    traces = InMemoryTraceRepository()
    runner = _runner(
        settings,
        "investigation:pp-g-001",
        [SourceType.behavior, SourceType.feedback, SourceType.change],
        _report("investigation:pp-g-001", ["behavior:segment:001"]),
        traces,
        budget=RunBudget(max_steps=2),
    )
    with pytest.raises(BudgetExceededError):
        runner.run("investigation:pp-g-001", run_id="dry-run:test:budget")
    assert traces.runs["dry-run:test:budget"]["status"] == "budget_exceeded"
