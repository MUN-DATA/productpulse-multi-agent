from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from langgraph.types import Command

from app.baseline.contracts import ModelCallResult, ModelUsage
from app.config import Settings
from app.models.diagnosis import ConfidenceLevel, ScopeDimension
from app.models.evidence import SourceType
from app.multi_agent.checkpoint import postgres_checkpointer
from app.multi_agent.phase4_graph import build_review_and_hitl_graph
from app.multi_agent.planner import ExperimentPlanner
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
from app.multi_agent.runtime import build_default_investigation_graph
from app.multi_agent.workflow import PostgresWorkflowWriter
from app.repositories.investigation import InvestigationRepository

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


class ScriptedReviewer:
    def __init__(self, draft: ReviewDraft) -> None:
        self.draft = draft

    @property
    def model_name(self):
        return "scripted-reviewer"

    def review(self, task, evidence, review_round):
        return ModelCallResult(self.draft, ModelUsage())


class NoOpFollowUpExecutor:
    def execute(self, task, request):
        return []


def pp_g_001_review() -> ReviewDraft:
    scope = [
        ScopeDimension(name="platform", values=["android"]),
        ScopeDimension(name="region", values=["MY", "ID"]),
    ]
    return ReviewDraft(
        anomaly_summary="Synthetic Android signup decline after v3.8.",
        affected_scope=scope,
        hypotheses=[
            ReviewHypothesis(
                hypothesis_id="H1",
                statement="Phone formatting change is supported and requires validation.",
                confidence=ConfidenceLevel.medium,
                supporting_evidence_ids=["behavior:funnel:001", "change:flag:001"],
                contradicting_evidence_ids=["behavior:counter:001"],
                information_gaps=[],
                relationship_to_primary_anomaly=(
                    HypothesisRelationship.primary_candidate
                ),
                scope_alignment=ScopeAlignment.full,
                metric_alignment=MetricAlignment.direct,
                rank_rationale="It explains the main metric and affected population.",
            )
        ],
        known_facts=["The synthetic decline is localized to Android."],
        unknowns=["Causality remains unverified."],
        validation_intent=ValidationIntent(
            recommended_action="Create a Mock limited-scope formatter rollback experiment.",
            target_scope=scope,
            primary_metrics=["phone_submit_to_otp_request", "signup_completion"],
            guardrail_metrics=["otp_success_rate", "crash_rate"],
            risks=["Rollback may affect valid local-number formatting."],
            stop_conditions=["Signup completion declines further."],
            rollback_conditions=["OTP success or crash rate deteriorates."],
        ),
        follow_up_requests=[],
        action_ready=True,
    )


def cleanup(thread_ids: list[str]) -> None:
    with psycopg.connect(DATABASE_URL) as connection:
        with connection.transaction():
            rows = connection.execute(
                "SELECT artifact_id FROM runtime.approval_decisions "
                "WHERE thread_id = ANY(%s) AND artifact_id IS NOT NULL",
                (thread_ids,),
            ).fetchall()
            artifact_ids = [row[0] for row in rows]
            connection.execute(
                "DELETE FROM runtime.approval_decisions WHERE thread_id = ANY(%s)",
                (thread_ids,),
            )
            if artifact_ids:
                connection.execute(
                    "DELETE FROM runtime.mock_artifacts WHERE artifact_id = ANY(%s)",
                    (artifact_ids,),
                )


def _workflow_context():
    settings = Settings(database_url=DATABASE_URL)
    task = InvestigationRepository(settings).get("investigation:pp-g-001")
    report = ExperimentPlanner().plan(task, pp_g_001_review())
    return task, report, PostgresWorkflowWriter(settings)


def test_approval_rejection_does_not_create_mock_artifact() -> None:
    task, report, writer = _workflow_context()
    thread_id = f"phase5-rejected-{uuid4()}"
    try:
        rejected = writer.record_decision(
            thread_id=thread_id,
            task=task,
            report=report,
            approved=False,
            reason="rejected integration test",
        )
        assert rejected["artifact_id"] is None
        with psycopg.connect(DATABASE_URL) as connection:
            artifact_id = connection.execute(
                "SELECT artifact_id FROM runtime.approval_decisions WHERE thread_id = %s",
                (thread_id,),
            ).fetchone()[0]
        assert artifact_id is None
    finally:
        cleanup([thread_id])


def test_repeated_approval_is_idempotent() -> None:
    task, report, writer = _workflow_context()
    thread_id = f"phase5-idempotent-{uuid4()}"
    try:
        first = writer.record_decision(
            thread_id=thread_id,
            task=task,
            report=report,
            approved=True,
            reason="approved integration test",
        )
        replay = writer.record_decision(
            thread_id=thread_id,
            task=task,
            report=report,
            approved=True,
            reason="approved integration test",
        )
        assert first["artifact_id"] is not None and first["created"] is True
        assert replay == {**first, "created": False}
        with psycopg.connect(DATABASE_URL) as connection:
            count = connection.execute(
                "SELECT count(*) FROM runtime.mock_artifacts WHERE artifact_id = %s",
                (first["artifact_id"],),
            ).fetchone()[0]
        assert count == 1
    finally:
        cleanup([thread_id])


def test_conflicting_replay_preserves_original_audit_decision() -> None:
    task, report, writer = _workflow_context()
    thread_id = f"phase5-conflict-{uuid4()}"
    try:
        first = writer.record_decision(
            thread_id=thread_id,
            task=task,
            report=report,
            approved=True,
            reason="original approval",
        )
        with pytest.raises(ValueError, match="Conflicting replay"):
            writer.record_decision(
                thread_id=thread_id,
                task=task,
                report=report,
                approved=False,
                reason="changed decision",
            )
        with psycopg.connect(DATABASE_URL) as connection:
            decision = connection.execute(
                "SELECT approved, reason, artifact_id FROM runtime.approval_decisions "
                "WHERE thread_id = %s",
                (thread_id,),
            ).fetchone()
        assert decision == (True, "original approval", first["artifact_id"])
    finally:
        cleanup([thread_id])


def test_concurrent_identical_approvals_are_idempotent() -> None:
    task, report, writer = _workflow_context()
    thread_id = f"phase5-concurrent-idempotent-{uuid4()}"
    barrier = Barrier(2)

    def approve():
        barrier.wait()
        return writer.record_decision(
            thread_id=thread_id,
            task=task,
            report=report,
            approved=True,
            reason="concurrent approval",
        )

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: approve(), range(2)))

        assert sorted(result["created"] for result in results) == [False, True]
        assert results[0]["artifact_id"] == results[1]["artifact_id"]
        with psycopg.connect(DATABASE_URL) as connection:
            decision_count = connection.execute(
                "SELECT count(*) FROM runtime.approval_decisions WHERE thread_id = %s",
                (thread_id,),
            ).fetchone()[0]
            artifact_count = connection.execute(
                "SELECT count(*) FROM runtime.mock_artifacts WHERE artifact_id = %s",
                (results[0]["artifact_id"],),
            ).fetchone()[0]
        assert (decision_count, artifact_count) == (1, 1)
    finally:
        cleanup([thread_id])


def test_concurrent_conflicting_approvals_preserve_one_consistent_decision() -> None:
    task, report, writer = _workflow_context()
    thread_id = f"phase5-concurrent-conflict-{uuid4()}"
    barrier = Barrier(2)

    def decide(approved: bool):
        barrier.wait()
        try:
            result = writer.record_decision(
                thread_id=thread_id,
                task=task,
                report=report,
                approved=approved,
                reason=f"concurrent decision {approved}",
            )
            return ("accepted", approved, result)
        except ValueError as error:
            return ("conflict", approved, str(error))

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(decide, [True, False]))

        assert sorted(item[0] for item in outcomes) == ["accepted", "conflict"]
        accepted = next(item for item in outcomes if item[0] == "accepted")
        with psycopg.connect(DATABASE_URL) as connection:
            decision = connection.execute(
                "SELECT approved, reason, artifact_id FROM runtime.approval_decisions "
                "WHERE thread_id = %s",
                (thread_id,),
            ).fetchone()
            artifact_count = connection.execute(
                "SELECT count(*) FROM runtime.mock_artifacts WHERE investigation_id = %s "
                "AND artifact_id = %s",
                (task.investigation_id, decision[2]),
            ).fetchone()[0] if decision[2] else 0

        assert decision[0] is accepted[1]
        assert decision[1] == f"concurrent decision {accepted[1]}"
        assert artifact_count == (1 if accepted[1] else 0)
    finally:
        cleanup([thread_id])


def test_one_follow_up_is_idempotent_and_second_attempt_is_refused() -> None:
    settings = Settings(database_url=DATABASE_URL)
    task = InvestigationRepository(settings).get("investigation:pp-g-005")
    writer = PostgresWorkflowWriter(settings)
    request = FollowUpRequest(
        source_type=SourceType.behavior,
        summary="Check inventory availability and variant exposure.",
        required_fields=["inventory_available", "filter_exposure", "model_exposure"],
        blocks_requested_action=True,
    )
    thread_id = f"phase4-follow-up-{uuid4()}"
    first = writer.record_follow_up(task, request, thread_id=thread_id, attempt=1)
    replay = writer.record_follow_up(task, request, thread_id=thread_id, attempt=1)
    try:
        assert first == replay
        with pytest.raises(ValueError, match="exactly one"):
            writer.record_follow_up(task, request, thread_id=thread_id, attempt=2)
        with pytest.raises(ValueError, match="Conflicting replay"):
            writer.record_follow_up(
                task,
                request.model_copy(update={"summary": "A different follow-up request."}),
                thread_id=thread_id,
                attempt=1,
            )
    finally:
        with psycopg.connect(DATABASE_URL) as connection:
            connection.execute(
                "DELETE FROM runtime.follow_up_requests WHERE follow_up_id = %s",
                (first["follow_up_id"],),
            )
            connection.execute(
                "DELETE FROM runtime.information_gaps WHERE gap_id = %s",
                (first["gap_id"],),
            )


def test_postgres_checkpoint_resumes_after_connection_reopen() -> None:
    settings = Settings(database_url=DATABASE_URL)
    writer = PostgresWorkflowWriter(settings)
    thread_id = f"phase4-cross-connection-{uuid4()}"
    config = {"configurable": {"thread_id": thread_id}}
    try:
        with postgres_checkpointer(settings) as saver:
            graph = build_review_and_hitl_graph(
                investigation_graph=build_default_investigation_graph(settings),
                reviewer=EvidenceReviewer(ScriptedReviewer(pp_g_001_review())),
                planner=ExperimentPlanner(),
                follow_up_executor=NoOpFollowUpExecutor(),
                workflow_writer=writer,
                checkpointer=saver,
            )
            paused = graph.invoke(
                {"investigation_id": "investigation:pp-g-001"},
                config=config,
            )
            assert paused["__interrupt__"][0].value["type"] == "approval_required"

        with postgres_checkpointer(settings) as reopened_saver:
            reopened_graph = build_review_and_hitl_graph(
                investigation_graph=build_default_investigation_graph(settings),
                reviewer=EvidenceReviewer(ScriptedReviewer(pp_g_001_review())),
                planner=ExperimentPlanner(),
                follow_up_executor=NoOpFollowUpExecutor(),
                workflow_writer=writer,
                checkpointer=reopened_saver,
            )
            resumed = reopened_graph.invoke(
                Command(resume={"approved": True, "reason": "owner approved"}),
                config=config,
            )
            assert resumed["approval"]["approved"] is True
            assert resumed["action_write"]["artifact_id"] is not None
            reopened_saver.delete_thread(thread_id)
    finally:
        cleanup([thread_id])
