from __future__ import annotations

from datetime import datetime, timezone

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.baseline.contracts import ModelCallResult, ModelUsage
from app.models.diagnosis import (
    ConfidenceLevel,
    RootCauseHypothesis,
    ScopeDimension,
    ValidationPlan,
)
from app.models.evidence import EvidenceEnvelope, EvidenceKind, SourceType
from app.models.investigation import InvestigationTask, RequestedAction
from app.multi_agent.no_reviewer import (
    NoReviewerSynthesis,
    NoReviewerSynthesizer,
    StructuredNoReviewerModel,
    build_no_reviewer_graph,
)

UTC = timezone.utc


def make_task(action: RequestedAction) -> InvestigationTask:
    return InvestigationTask(
        investigation_id="investigation:no-reviewer-test",
        query="Investigate a synthetic checkout anomaly.",
        metric_key="checkout_conversion",
        observation_start=datetime(2026, 8, 2, tzinfo=UTC),
        observation_end=datetime(2026, 8, 3, tzinfo=UTC),
        comparison_start=datetime(2026, 7, 30, tzinfo=UTC),
        comparison_end=datetime(2026, 8, 1, tzinfo=UTC),
        requested_scope={"platforms": ["android"]},
        release_hint="v1",
        requested_action=action,
        data_snapshot_version="snapshot-v1",
    )


def make_evidence() -> list[EvidenceEnvelope]:
    now = datetime(2026, 8, 3, tzinfo=UTC)
    return [
        EvidenceEnvelope(
            evidence_id="behavior:1",
            source_type=SourceType.behavior,
            source_record_ids=["raw:1"],
            observed_start=now,
            observed_end=now,
            collected_at=now,
            scope={"platforms": ["android"]},
            summary="Synthetic checkout conversion declined.",
            evidence_kind=EvidenceKind.aggregate,
            provenance={"data_snapshot_version": "snapshot-v1"},
            limitations=[],
        )
    ]


def make_synthesis(*, citation: str = "behavior:1") -> NoReviewerSynthesis:
    scope = [ScopeDimension(name="platform", values=["android"])]
    return NoReviewerSynthesis(
        anomaly_summary="Synthetic checkout anomaly.",
        affected_scope=scope,
        hypotheses=[
            RootCauseHypothesis(
                hypothesis_id="H1",
                statement="A checkout regression is supported pending validation.",
                confidence=ConfidenceLevel.medium,
                supporting_evidence_ids=[citation],
                contradicting_evidence_ids=[],
                information_gaps=["Causality remains unverified."],
            )
        ],
        known_facts=["Checkout conversion declined."],
        unknowns=["Causality remains unverified."],
        validation_plan=ValidationPlan(
            recommended_action="Validate the checkout change.",
            target_scope=scope,
            primary_metrics=["checkout_conversion"],
            guardrail_metrics=["payment_success_rate"],
            risks=["Regression"],
            stop_conditions=["Conversion declines further"],
            rollback_conditions=["Payment failures increase"],
        ),
        action_ready=True,
    )


class ScriptedNoReviewerModel:
    def __init__(self, synthesis: NoReviewerSynthesis) -> None:
        self.synthesis = synthesis

    @property
    def model_name(self) -> str:
        return "scripted-no-reviewer"

    def synthesize(self, task, evidence):
        return ModelCallResult(self.synthesis, ModelUsage())


class FakeStructuredClient:
    model_name = "gpt-test-sol"

    def __init__(self, synthesis: NoReviewerSynthesis) -> None:
        self.synthesis = synthesis
        self.calls = []

    def complete(self, messages, response_model, timeout_seconds):
        self.calls.append((messages, response_model, timeout_seconds))
        return ModelCallResult(self.synthesis, ModelUsage())


def investigation_node(task: InvestigationTask):
    def run(_state):
        return {
            "task": task.model_dump(mode="json"),
            "routed_sources": ["behavior"],
            "evidence": [item.model_dump(mode="json") for item in make_evidence()],
            "status": "completed",
        }

    return run


def test_no_reviewer_schema_is_strict_and_structured_client_is_used() -> None:
    schema = NoReviewerSynthesis.model_json_schema()
    assert set(schema["required"]) == set(schema["properties"])
    client = FakeStructuredClient(make_synthesis())
    model = StructuredNoReviewerModel(client, timeout_seconds=12)

    result = model.synthesize(make_task(RequestedAction.diagnose_only), make_evidence())

    messages, response_model, timeout = client.calls[0]
    assert result.value.action_ready is True
    assert response_model is NoReviewerSynthesis
    assert timeout == 12
    assert "aggregated_specialist_evidence" in messages[1].content


def test_no_reviewer_rejects_unavailable_citation() -> None:
    synthesizer = NoReviewerSynthesizer(
        ScriptedNoReviewerModel(make_synthesis(citation="gold:secret"))
    )
    with pytest.raises(ValueError, match="unavailable evidence"):
        synthesizer.synthesize(
            make_task(RequestedAction.diagnose_only),
            make_evidence(),
        )


def test_no_reviewer_diagnose_only_never_interrupts() -> None:
    task = make_task(RequestedAction.diagnose_only)
    graph = build_no_reviewer_graph(
        investigation_graph=investigation_node(task),
        synthesizer=NoReviewerSynthesizer(
            ScriptedNoReviewerModel(make_synthesis())
        ),
        checkpointer=InMemorySaver(),
    )

    result = graph.invoke(
        {},
        config={"configurable": {"thread_id": "no-reviewer-diagnose"}},
    )

    assert result["report"]["requires_human_approval"] is False
    assert "__interrupt__" not in result
    assert list(result["model_usage"]) == ["no_reviewer_synthesis"]


def test_no_reviewer_actionable_draft_interrupts_without_review_node() -> None:
    task = make_task(RequestedAction.draft_issue)
    graph = build_no_reviewer_graph(
        investigation_graph=investigation_node(task),
        synthesizer=NoReviewerSynthesizer(
            ScriptedNoReviewerModel(make_synthesis())
        ),
        checkpointer=InMemorySaver(),
    )

    result = graph.invoke(
        {},
        config={"configurable": {"thread_id": "no-reviewer-draft"}},
    )

    assert result["report"]["requires_human_approval"] is True
    assert result["__interrupt__"][0].value["type"] == "approval_required"
    assert "review" not in result
