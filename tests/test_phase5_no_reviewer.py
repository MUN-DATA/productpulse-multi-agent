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


def make_evidence(
    *, evidence_kind: EvidenceKind = EvidenceKind.aggregate
) -> list[EvidenceEnvelope]:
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
            evidence_kind=evidence_kind,
            provenance={"data_snapshot_version": "snapshot-v1"},
            limitations=[],
        )
    ]


def make_synthesis(
    *,
    citation: str = "behavior:1",
    action_ready: bool = True,
    blocking_evidence_gaps: list[str] | None = None,
) -> NoReviewerSynthesis:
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
        blocking_evidence_gaps=blocking_evidence_gaps or [],
        action_ready=action_ready,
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


def test_complete_experiment_draft_interrupts_when_model_readiness_is_false() -> None:
    task = make_task(RequestedAction.draft_experiment)
    graph = build_no_reviewer_graph(
        investigation_graph=investigation_node(task),
        synthesizer=NoReviewerSynthesizer(
            ScriptedNoReviewerModel(make_synthesis(action_ready=False))
        ),
        checkpointer=InMemorySaver(),
    )

    result = graph.invoke(
        {},
        config={"configurable": {"thread_id": "dev-experiment-hitl-regression"}},
    )

    assert result["report"]["requires_human_approval"] is True
    assert result["__interrupt__"][0].value["type"] == "approval_required"
    assert result["raw_synthesis"]["action_ready"] is False
    assert result["approval_policy_audit"] == {
        "policy_version": "deterministic-approval-v0.2",
        "reason_code": "mock_experiment_requires_owner_approval",
        "requires_human_approval": True,
    }


def test_explicit_blocking_gap_prevents_experiment_approval() -> None:
    task = make_task(RequestedAction.draft_experiment)
    graph = build_no_reviewer_graph(
        investigation_graph=investigation_node(task),
        synthesizer=NoReviewerSynthesizer(
            ScriptedNoReviewerModel(
                make_synthesis(blocking_evidence_gaps=["Exposure logging unavailable"])
            )
        ),
        checkpointer=InMemorySaver(),
    )

    result = graph.invoke(
        {},
        config={"configurable": {"thread_id": "dev-experiment-blocked"}},
    )

    assert result["report"]["requires_human_approval"] is False
    assert "__interrupt__" not in result


def test_counter_evidence_is_reclassified_from_support_to_scope_gap() -> None:
    task = make_task(RequestedAction.diagnose_only)

    def counter_investigation(_state):
        counter_evidence = make_evidence(
            evidence_kind=EvidenceKind.counter_evidence
        )[0].model_copy(update={"scope": {"platform": "web"}})
        return {
            "task": task.model_dump(mode="json"),
            "routed_sources": ["behavior"],
            "evidence": [counter_evidence.model_dump(mode="json")],
            "status": "completed",
        }

    graph = build_no_reviewer_graph(
        investigation_graph=counter_investigation,
        synthesizer=NoReviewerSynthesizer(
            ScriptedNoReviewerModel(make_synthesis())
        ),
        checkpointer=InMemorySaver(),
    )

    result = graph.invoke(
        {},
        config={"configurable": {"thread_id": "dev-scope-gap-regression"}},
    )

    assert result["report"]["hypotheses"][0]["supporting_evidence_ids"] == []
    assert result["evidence_role_audit"] == [
        {
            "hypothesis_id": "H1",
            "evidence_id": "behavior:1",
            "original_role": "support",
            "corrected_role": "scope_gap",
            "reason_code": "counter_evidence_cannot_be_positive_support",
        }
    ]


def test_same_scope_counter_evidence_is_reclassified_as_contradiction() -> None:
    task = make_task(RequestedAction.diagnose_only)

    def counter_investigation(_state):
        return {
            "task": task.model_dump(mode="json"),
            "routed_sources": ["behavior"],
            "evidence": [
                item.model_dump(mode="json")
                for item in make_evidence(evidence_kind=EvidenceKind.counter_evidence)
            ],
            "status": "completed",
        }

    graph = build_no_reviewer_graph(
        investigation_graph=counter_investigation,
        synthesizer=NoReviewerSynthesizer(
            ScriptedNoReviewerModel(make_synthesis())
        ),
        checkpointer=InMemorySaver(),
    )

    result = graph.invoke(
        {},
        config={"configurable": {"thread_id": "dev-contradiction-regression"}},
    )

    hypothesis = result["report"]["hypotheses"][0]
    assert hypothesis["supporting_evidence_ids"] == []
    assert hypothesis["contradicting_evidence_ids"] == ["behavior:1"]
    assert result["evidence_role_audit"][0]["corrected_role"] == "contradict"
