from __future__ import annotations

from decimal import Decimal

from app.baseline.budget import RunBudget
from app.baseline.contracts import ModelCallResult, ModelUsage
from app.evaluation.direct_llm import DirectLLMSanityModel, DirectLLMSynthesis
from app.evaluation.direct_runner import DirectLLMRunner
from app.models.diagnosis import (
    ConfidenceLevel,
    RootCauseHypothesis,
    ScopeDimension,
    ValidationPlan,
)
from app.models.investigation import InvestigationTask, RequestedAction
from app.observability.trace import InMemoryTraceRepository


class StubInvestigationRepository:
    def get(self, investigation_id: str) -> InvestigationTask:
        return InvestigationTask(
            investigation_id=investigation_id,
            query="Synthetic alert",
            metric_key="conversion",
            observation_start="2026-09-01T00:00:00Z",
            observation_end="2026-09-08T00:00:00Z",
            comparison_start="2026-08-25T00:00:00Z",
            comparison_end="2026-09-01T00:00:00Z",
            requested_scope={},
            release_hint=None,
            requested_action=RequestedAction.diagnose_only,
            data_snapshot_version="synthetic-test",
        )


class StubClient:
    model_name = "stub-direct-model"

    def complete(self, messages, response_model, timeout_seconds):
        assert response_model is DirectLLMSynthesis
        return ModelCallResult(
            DirectLLMSynthesis(
                anomaly_summary="No internal evidence was available.",
                affected_scope=[ScopeDimension(name="scope", values=["unknown"])],
                hypotheses=[
                    RootCauseHypothesis(
                        hypothesis_id="H1",
                        statement="A cautious public-task-only hypothesis.",
                        confidence=ConfidenceLevel.low,
                        supporting_evidence_ids=[],
                        contradicting_evidence_ids=[],
                        information_gaps=["Internal evidence is unavailable."],
                    )
                ],
                known_facts=["An alert was supplied."],
                unknowns=["The cause is unknown."],
                validation_plan=ValidationPlan(
                    recommended_action="Inspect internal evidence.",
                    target_scope=[ScopeDimension(name="scope", values=["unknown"])],
                    primary_metrics=["conversion"],
                    guardrail_metrics=["errors"],
                    risks=["False attribution"],
                    stop_conditions=["Stop if no anomaly is reproduced."],
                    rollback_conditions=[],
                ),
            ),
            ModelUsage(100, 50, Decimal("0.01")),
        )


def test_direct_llm_runner_traces_usage_without_tools_or_approval() -> None:
    traces = InMemoryTraceRepository()
    runner = DirectLLMRunner(
        StubInvestigationRepository(),
        DirectLLMSanityModel(StubClient()),
        traces,
        budget=RunBudget(),
        prompt_version="direct-test",
    )

    result = runner.run("investigation:pp-g-020", "direct-test-run")

    assert result.used_steps == 1
    assert result.estimated_cost_usd == Decimal("0.01")
    assert result.report.requires_human_approval is False
    assert traces.runs["direct-test-run"]["selected_sources"] == []
