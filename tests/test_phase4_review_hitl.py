from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.baseline.contracts import ModelCallResult, ModelUsage
from app.models.diagnosis import ConfidenceLevel, ScopeDimension
from app.models.evidence import EvidenceEnvelope, EvidenceKind, SourceType
from app.models.investigation import InvestigationTask, RequestedAction
from app.multi_agent.phase4_graph import build_review_and_hitl_graph
from app.multi_agent.planner import ExperimentPlanner, rank_review_hypotheses
from app.multi_agent.review import (
    EvidenceReviewer,
    FollowUpRequest,
    HypothesisRelationship,
    MetricAlignment,
    ReviewDraft,
    ReviewHypothesis,
    ScopeAlignment,
    ValidationIntent,
)
from app.multi_agent.structured_reviewer import StructuredReviewerModel

UTC = timezone.utc


def make_task(action: RequestedAction) -> InvestigationTask:
    return InvestigationTask(
        investigation_id="investigation:phase4-test",
        query="Investigate a synthetic checkout anomaly after release",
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


def evidence() -> list[EvidenceEnvelope]:
    now = datetime(2026, 8, 3, tzinfo=UTC)
    return [
        EvidenceEnvelope(
            evidence_id="behavior:1",
            source_type=SourceType.behavior,
            source_record_ids=["behavior-raw:1"],
            observed_start=now,
            observed_end=now,
            collected_at=now,
            scope={"platforms": ["android"]},
            summary="Synthetic checkout conversion declined for Android.",
            evidence_kind=EvidenceKind.aggregate,
            provenance={"data_snapshot_version": "snapshot-v1"},
            limitations=[],
        ),
        EvidenceEnvelope(
            evidence_id="change:1",
            source_type=SourceType.change,
            source_record_ids=["change-raw:1"],
            observed_start=now,
            observed_end=now,
            collected_at=now,
            scope={"platforms": ["android"]},
            summary="Synthetic release affected the checkout module.",
            evidence_kind=EvidenceKind.change_record,
            provenance={"data_snapshot_version": "snapshot-v1"},
            limitations=["Temporal proximity alone is not causal evidence."],
        ),
    ]


def review_draft(*, blocking_gap: bool = False, citation: str = "behavior:1") -> ReviewDraft:
    follow_ups = []
    if blocking_gap:
        follow_ups = [
            FollowUpRequest(
                source_type=SourceType.behavior,
                summary="Check exposure by variant before drafting an experiment.",
                required_fields=["variant_exposure"],
                blocks_requested_action=True,
            )
        ]
    return ReviewDraft(
        anomaly_summary="Synthetic Android checkout anomaly after release.",
        affected_scope=[ScopeDimension(name="platform", values=["android"])],
        hypotheses=[
            ReviewHypothesis(
                hypothesis_id="H1",
                statement="The checkout change is supported as a hypothesis pending validation.",
                confidence=ConfidenceLevel.medium,
                supporting_evidence_ids=[citation, "change:1"],
                contradicting_evidence_ids=[],
                information_gaps=["Variant-level exposure is unavailable."],
                relationship_to_primary_anomaly=(
                    HypothesisRelationship.alternative
                    if blocking_gap
                    else HypothesisRelationship.primary_candidate
                ),
                scope_alignment=ScopeAlignment.full,
                metric_alignment=MetricAlignment.direct,
                rank_rationale="It directly explains the main metric and scope.",
            )
        ],
        known_facts=["Android checkout conversion declined."],
        unknowns=["Causal effect remains unverified."],
        validation_intent=ValidationIntent(
            recommended_action="Run a synthetic limited-scope rollback validation.",
            target_scope=[ScopeDimension(name="platform", values=["android"])],
            primary_metrics=["checkout_conversion"],
            guardrail_metrics=["payment_success_rate"],
            risks=["Temporary variant imbalance"],
            stop_conditions=["Primary metric declines further"],
            rollback_conditions=["Guardrail metric deteriorates"],
        ),
        follow_up_requests=follow_ups,
        action_ready=not blocking_gap,
    )


def test_reviewer_rejects_counter_evidence_as_positive_support() -> None:
    counter = evidence()[0].model_copy(
        update={"evidence_kind": EvidenceKind.counter_evidence}
    )
    reviewer = EvidenceReviewer(ScriptedReviewerModel(review_draft()))

    with pytest.raises(ValueError, match="cannot be cited as positive support"):
        reviewer.review(
            make_task(RequestedAction.diagnose_only),
            [counter, evidence()[1]],
        )


class ScriptedReviewerModel:
    def __init__(self, draft: ReviewDraft) -> None:
        self.draft = draft
        self.calls = 0

    @property
    def model_name(self):
        return "scripted-reviewer"

    def review(self, task, available_evidence, review_round):
        self.calls += 1
        return ModelCallResult(self.draft, ModelUsage())


class MemoryWorkflowWriter:
    def __init__(self) -> None:
        self.follow_ups = []
        self.decisions = []

    def record_follow_up(self, task, request, *, thread_id, attempt):
        result = {"gap_id": "gap:memory", "follow_up_id": "followup:memory", "attempt": attempt}
        self.follow_ups.append(result)
        return result

    def record_decision(self, **decision):
        self.decisions.append(decision)
        approved = decision["approved"]
        return {
            "decision_id": "approval:memory",
            "artifact_id": "artifact:memory" if approved else None,
            "created": True,
        }

    def complete_follow_up(self, *, gap_id, follow_up_id):
        return None


class MemoryFollowUpExecutor:
    def execute(self, task, request):
        return []


class ResolvingReviewerModel:
    @property
    def model_name(self):
        return "resolving-reviewer"

    def review(self, task, available_evidence, review_round):
        if review_round == 1:
            draft = review_draft(blocking_gap=True)
        else:
            draft = review_draft(citation="behavior:followup")
        return ModelCallResult(draft, ModelUsage())


class ResolvingFollowUpExecutor:
    def execute(self, task, request):
        item = evidence()[0].model_copy(
            update={
                "evidence_id": "behavior:followup",
                "source_record_ids": ["behavior-raw:followup"],
                "summary": "Synthetic variant exposure follow-up is available.",
            }
        )
        return [item]


class DuplicateFollowUpExecutor:
    def execute(self, task, request):
        return [evidence()[0]]


class FakeStructuredClient:
    model_name = "gpt-test-reviewer"

    def __init__(self, draft):
        self.draft = draft
        self.calls = []

    def complete(self, messages, response_model, timeout_seconds):
        self.calls.append((messages, response_model, timeout_seconds))
        return ModelCallResult(
            self.draft,
            ModelUsage(
                input_tokens=120,
                output_tokens=80,
                estimated_cost_usd=Decimal("0.001"),
            ),
        )


def investigation_node(task: InvestigationTask):
    def run(_state):
        return {
            "task": task.model_dump(mode="json"),
            "evidence": [item.model_dump(mode="json") for item in evidence()],
            "status": "completed",
        }

    return run


def graph_for(
    task: InvestigationTask,
    draft: ReviewDraft,
    saver: InMemorySaver,
    writer: MemoryWorkflowWriter | None = None,
):
    return build_review_and_hitl_graph(
        investigation_graph=investigation_node(task),
        reviewer=EvidenceReviewer(ScriptedReviewerModel(draft)),
        planner=ExperimentPlanner(),
        follow_up_executor=MemoryFollowUpExecutor(),
        workflow_writer=writer or MemoryWorkflowWriter(),
        checkpointer=saver,
    )


def test_reviewer_rejects_unavailable_citation() -> None:
    reviewer = EvidenceReviewer(ScriptedReviewerModel(review_draft(citation="gold:secret")))
    with pytest.raises(ValueError, match="unavailable evidence"):
        reviewer.review(make_task(RequestedAction.diagnose_only), evidence())


def test_structured_reviewer_uses_strict_contract_and_records_usage() -> None:
    client = FakeStructuredClient(review_draft())
    model = StructuredReviewerModel(client, timeout_seconds=12)
    reviewer = EvidenceReviewer(model)

    result = reviewer.review(
        make_task(RequestedAction.diagnose_only),
        evidence(),
        review_round=1,
    )

    messages, response_model, timeout = client.calls[0]
    assert model.model_name == "gpt-test-reviewer"
    assert response_model is ReviewDraft
    assert timeout == 12
    assert '"review_round":1' in messages[1].content
    assert result.usage.input_tokens == 120


def test_reviewer_json_schema_requires_every_declared_property() -> None:
    schema = ReviewDraft.model_json_schema()
    assert set(schema["required"]) == set(schema["properties"])
    follow_up = schema["$defs"]["FollowUpRequest"]
    assert set(follow_up["required"]) == set(follow_up["properties"])
    hypothesis = schema["$defs"]["ReviewHypothesis"]
    assert hypothesis["properties"]["supporting_evidence_ids"]["minItems"] == 1


def test_reviewer_rejects_even_low_confidence_unsupported_speculation() -> None:
    hypothesis = review_draft().hypotheses[0].model_copy(
        update={
            "confidence": ConfidenceLevel.low,
            "supporting_evidence_ids": [],
        }
    )
    with pytest.raises(ValueError, match="at least 1 item"):
        ReviewDraft.model_validate(
            review_draft().model_copy(
                update={"hypotheses": [hypothesis]}
            ).model_dump(mode="json")
        )


def test_narrow_loud_issue_is_ranked_below_broad_primary_candidate() -> None:
    narrow_crash = ReviewHypothesis(
        hypothesis_id="H-crash",
        statement="A real crash affects a narrow legacy-device population.",
        confidence=ConfidenceLevel.high,
        supporting_evidence_ids=["behavior:1"],
        contradicting_evidence_ids=[],
        information_gaps=["Exact retention contribution is unknown."],
        relationship_to_primary_anomaly=HypothesisRelationship.contributing_issue,
        scope_alignment=ScopeAlignment.partial,
        metric_alignment=MetricAlignment.indirect,
        rank_rationale="Real but too narrow to explain the broad primary anomaly.",
    )
    broad_change = ReviewHypothesis(
        hypothesis_id="H-primary",
        statement="A broad configuration change aligns with the primary metric.",
        confidence=ConfidenceLevel.medium,
        supporting_evidence_ids=["change:1"],
        contradicting_evidence_ids=[],
        information_gaps=["A controlled validation is still required."],
        relationship_to_primary_anomaly=HypothesisRelationship.primary_candidate,
        scope_alignment=ScopeAlignment.full,
        metric_alignment=MetricAlignment.direct,
        rank_rationale="It explains the main metric across the main population.",
    )

    ranked = rank_review_hypotheses([narrow_crash, broad_change])

    assert [item.hypothesis_id for item in ranked] == ["H-primary", "H-crash"]


def test_diagnose_only_completes_without_interrupt() -> None:
    saver = InMemorySaver()
    graph = graph_for(
        make_task(RequestedAction.diagnose_only), review_draft(), saver
    )
    config = {"configurable": {"thread_id": "phase4-diagnose-only"}}

    result = graph.invoke({}, config=config)

    assert result["report"]["requires_human_approval"] is False
    assert result["model_usage"]["reviewer_round_1"]["input_tokens"] == 0
    assert "__interrupt__" not in result


def test_blocking_gap_prevents_premature_hitl() -> None:
    saver = InMemorySaver()
    writer = MemoryWorkflowWriter()
    model = ScriptedReviewerModel(review_draft(blocking_gap=True))
    graph = build_review_and_hitl_graph(
        investigation_graph=investigation_node(
            make_task(RequestedAction.draft_experiment)
        ),
        reviewer=EvidenceReviewer(model),
        planner=ExperimentPlanner(),
        follow_up_executor=MemoryFollowUpExecutor(),
        workflow_writer=writer,
        checkpointer=saver,
    )
    config = {"configurable": {"thread_id": "phase4-blocking-gap"}}

    result = graph.invoke({}, config=config)

    assert result["report"]["requires_human_approval"] is False
    assert result["review"]["follow_up_requests"][0]["blocks_requested_action"] is True
    assert "__interrupt__" not in result
    assert result["follow_up"]["attempt"] == 1
    assert result["follow_up"]["new_evidence_count"] == 0
    assert result["review_round"] == 1
    assert model.calls == 1
    assert len(writer.follow_ups) == 1


def test_nonblocking_follow_up_without_new_evidence_uses_existing_approval() -> None:
    saver = InMemorySaver()
    writer = MemoryWorkflowWriter()
    draft = review_draft().model_copy(
        update={
            "follow_up_requests": [
                FollowUpRequest(
                    source_type=SourceType.feedback,
                    summary="Collect more comments if they become available.",
                    required_fields=["additional_comment_ids"],
                    blocks_requested_action=False,
                )
            ]
        }
    )
    model = ScriptedReviewerModel(draft)
    graph = build_review_and_hitl_graph(
        investigation_graph=investigation_node(make_task(RequestedAction.draft_issue)),
        reviewer=EvidenceReviewer(model),
        planner=ExperimentPlanner(),
        follow_up_executor=MemoryFollowUpExecutor(),
        workflow_writer=writer,
        checkpointer=saver,
    )

    result = graph.invoke(
        {},
        config={"configurable": {"thread_id": "phase5-nonblocking-no-evidence"}},
    )

    assert result["follow_up"]["returned_evidence_count"] == 0
    assert result["follow_up"]["new_evidence_count"] == 0
    assert result["review_round"] == 1
    assert model.calls == 1
    assert result["__interrupt__"][0].value["type"] == "approval_required"


def test_duplicate_follow_up_evidence_does_not_trigger_second_review() -> None:
    saver = InMemorySaver()
    draft = review_draft(blocking_gap=True)
    model = ScriptedReviewerModel(draft)
    graph = build_review_and_hitl_graph(
        investigation_graph=investigation_node(
            make_task(RequestedAction.draft_experiment)
        ),
        reviewer=EvidenceReviewer(model),
        planner=ExperimentPlanner(),
        follow_up_executor=DuplicateFollowUpExecutor(),
        workflow_writer=MemoryWorkflowWriter(),
        checkpointer=saver,
    )

    result = graph.invoke(
        {},
        config={"configurable": {"thread_id": "phase5-duplicate-evidence"}},
    )

    assert result["follow_up"]["returned_evidence_count"] == 1
    assert result["follow_up"]["new_evidence_count"] == 0
    assert result["review_round"] == 1
    assert model.calls == 1


def test_exhausted_follow_up_can_remain_not_action_ready_without_new_request() -> None:
    saver = InMemorySaver()
    draft = review_draft().model_copy(update={"action_ready": False})
    graph = graph_for(make_task(RequestedAction.draft_experiment), draft, saver)

    result = graph.invoke(
        {},
        config={"configurable": {"thread_id": "phase4-not-action-ready"}},
    )

    assert result["report"]["requires_human_approval"] is False
    assert "__interrupt__" not in result


def test_one_follow_up_merges_evidence_and_returns_to_reviewer_once() -> None:
    saver = InMemorySaver()
    writer = MemoryWorkflowWriter()
    graph = build_review_and_hitl_graph(
        investigation_graph=investigation_node(
            make_task(RequestedAction.draft_experiment)
        ),
        reviewer=EvidenceReviewer(ResolvingReviewerModel()),
        planner=ExperimentPlanner(),
        follow_up_executor=ResolvingFollowUpExecutor(),
        workflow_writer=writer,
        checkpointer=saver,
    )
    config = {"configurable": {"thread_id": "phase4-resolved-follow-up"}}

    paused = graph.invoke({}, config=config)

    assert paused["review_round"] == 2
    assert paused["follow_up_attempts"] == 1
    assert paused["follow_up"]["new_evidence_count"] == 1
    assert "behavior:followup" in {item["evidence_id"] for item in paused["evidence"]}
    assert paused["__interrupt__"][0].value["type"] == "approval_required"
    assert len(writer.follow_ups) == 1


@pytest.mark.parametrize("approved", [True, False])
def test_actionable_draft_interrupts_and_resumes(approved: bool) -> None:
    saver = InMemorySaver()
    graph = graph_for(
        make_task(RequestedAction.draft_issue), review_draft(), saver
    )
    config = {"configurable": {"thread_id": f"phase4-approval-{approved}"}}

    paused = graph.invoke({}, config=config)
    resumed = graph.invoke(
        Command(resume={"approved": approved, "reason": "reviewed by owner"}),
        config=config,
    )

    assert paused["__interrupt__"][0].value["type"] == "approval_required"
    assert paused["report"]["requires_human_approval"] is True
    assert resumed["approval"] == {
        "approved": approved,
        "reason": "reviewed by owner",
    }
    assert resumed["action_write"]["artifact_id"] == (
        "artifact:memory" if approved else None
    )
    assert "__interrupt__" not in resumed
