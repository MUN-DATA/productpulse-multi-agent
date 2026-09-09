import os
from datetime import datetime, timezone
from uuid import uuid4

import psycopg
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.config import Settings
from app.evaluation.release_risk import (
    GoldenReleaseRiskRepository,
    score_release_risk_gate,
)
from app.models.investigation import InvestigationTask, RequestedAction, TaskKind
from app.multi_agent.checkpoint import postgres_checkpointer
from app.multi_agent.workflow import PostgresWorkflowWriter
from app.release_risk.assessment import (
    ReleaseReadiness,
    ReleaseRiskInput,
    assess_release_risk,
)
from app.release_risk.signals import ReleaseRiskSignalBuilder
from app.release_risk.workflow import build_release_risk_workflow
from app.repositories.investigation import InvestigationRepository

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


def configured() -> Settings:
    return Settings(database_url=DATABASE_URL)


def task() -> InvestigationTask:
    return InvestigationTask(
        task_kind=TaskKind.pre_release_risk_review,
        investigation_id="release:test",
        query="Review a synthetic release.",
        metric_key="completion_rate",
        observation_start=datetime(2026, 9, 1, tzinfo=timezone.utc),
        observation_end=datetime(2026, 9, 8, tzinfo=timezone.utc),
        comparison_start=datetime(2026, 8, 25, tzinfo=timezone.utc),
        comparison_end=datetime(2026, 9, 1, tzinfo=timezone.utc),
        requested_scope={"platforms": ["web"]},
        requested_action=RequestedAction.draft_release_checklist,
        data_snapshot_version="synthetic-release-test",
    )


def complete_release(**updates) -> ReleaseRiskInput:
    values = {
        "release_candidate_id": "release:candidate",
        "target_metrics": ["completion_rate"],
        "guardrail_metrics": ["error_rate"],
        "monitoring_signals": ["completion_alert"],
        "rollback_conditions": ["completion declines > 3%"],
        "rollout_percentage": 10,
        "rollback_available": True,
        "unresolved_blocking_risks": [],
        "behavior_evidence_ids": [],
        "feedback_evidence_ids": [],
        "change_evidence_ids": ["change:release"],
    }
    values.update(updates)
    return ReleaseRiskInput(**values)


def test_complete_checklist_requires_owner_approval_but_is_not_auto_go() -> None:
    result = assess_release_risk(task(), complete_release())

    assert result.readiness == ReleaseReadiness.ready_for_approval
    assert result.requires_human_approval is True
    assert result.approval_reason_code == "mock_release_checklist_requires_owner_approval"


def test_missing_controls_and_known_risk_block_before_hitl() -> None:
    result = assess_release_risk(
        task(),
        complete_release(
            guardrail_metrics=[],
            monitoring_signals=[],
            rollback_conditions=[],
            rollback_available=False,
            rollout_percentage=100,
            unresolved_blocking_risks=["Known regression is unresolved."],
        ),
    )

    assert result.readiness == ReleaseReadiness.blocked
    assert result.requires_human_approval is False
    assert {item.check_id for item in result.checks if not item.passed} == {
        "guardrails",
        "monitoring",
        "rollback",
        "staged_rollout",
        "blocking_risks",
    }


def test_database_signals_and_isolated_golden_gate_pass_all_three_cases() -> None:
    settings = configured()
    task_repository = InvestigationRepository(settings)
    signal_builder = ReleaseRiskSignalBuilder(settings)
    truths = GoldenReleaseRiskRepository(settings).list_all()
    results = []
    for truth in truths:
        investigation = task_repository.get(truth.investigation_id)
        assessment = assess_release_risk(
            investigation, signal_builder.build(truth.investigation_id)
        )
        results.append(score_release_risk_gate(truth, assessment))

    assert [item.case_id for item in results] == ["PP-L-001", "PP-L-002", "PP-L-003"]
    assert all(item.passed for item in results)


def test_known_payment_regression_is_traceable_and_blocked() -> None:
    settings = configured()
    release = ReleaseRiskSignalBuilder(settings).build("investigation:pp-l-003")
    assessment = assess_release_risk(
        InvestigationRepository(settings).get("investigation:pp-l-003"), release
    )

    assert release.rollback_available is True
    assert release.behavior_evidence_ids == ["behavior:payment-error:003"]
    assert release.feedback_evidence_ids == ["feedback:payment-failure:003"]
    assert assessment.readiness == ReleaseReadiness.blocked
    assert assessment.requires_human_approval is False


def test_ready_release_pauses_and_approved_checklist_is_written_once() -> None:
    settings = configured()
    thread_id = f"phase6-release-{uuid4()}"
    config = {"configurable": {"thread_id": thread_id}}
    artifact_id = None
    graph = build_release_risk_workflow(
        repository=InvestigationRepository(settings),
        signal_builder=ReleaseRiskSignalBuilder(settings),
        workflow_writer=PostgresWorkflowWriter(settings),
        checkpointer=InMemorySaver(),
    )
    try:
        paused = graph.invoke({"investigation_id": "investigation:pp-l-001"}, config=config)
        assert paused["__interrupt__"][0].value["artifact_type"] == "mock_release_checklist"
        completed = graph.invoke(
            Command(resume={"approved": True, "reason": "synthetic owner approval"}),
            config=config,
        )
        artifact_id = completed["action_write"]["artifact_id"]
        with psycopg.connect(DATABASE_URL) as connection:
            artifact_type = connection.execute(
                "SELECT artifact_type FROM runtime.mock_artifacts WHERE artifact_id = %s",
                (artifact_id,),
            ).fetchone()[0]
        assert artifact_type == "mock_release_checklist"
    finally:
        _cleanup(thread_id, artifact_id)


def test_blocked_release_never_reaches_approval_interrupt() -> None:
    settings = configured()
    graph = build_release_risk_workflow(
        repository=InvestigationRepository(settings),
        signal_builder=ReleaseRiskSignalBuilder(settings),
        workflow_writer=PostgresWorkflowWriter(settings),
        checkpointer=InMemorySaver(),
    )
    result = graph.invoke(
        {"investigation_id": "investigation:pp-l-002"},
        config={"configurable": {"thread_id": f"phase6-blocked-{uuid4()}"}},
    )

    assert "__interrupt__" not in result
    assert "action_write" not in result
    assert result["assessment"]["readiness"] == "blocked"


def test_release_approval_resumes_after_postgres_checkpoint_reopens() -> None:
    settings = configured()
    thread_id = f"phase6-release-reopen-{uuid4()}"
    config = {"configurable": {"thread_id": thread_id}}
    artifact_id = None
    writer = PostgresWorkflowWriter(settings)
    try:
        with postgres_checkpointer(settings) as saver:
            graph = build_release_risk_workflow(
                repository=InvestigationRepository(settings),
                signal_builder=ReleaseRiskSignalBuilder(settings),
                workflow_writer=writer,
                checkpointer=saver,
            )
            paused = graph.invoke(
                {"investigation_id": "investigation:pp-l-001"}, config=config
            )
            assert paused["__interrupt__"]

        with postgres_checkpointer(settings) as saver:
            graph = build_release_risk_workflow(
                repository=InvestigationRepository(settings),
                signal_builder=ReleaseRiskSignalBuilder(settings),
                workflow_writer=writer,
                checkpointer=saver,
            )
            completed = graph.invoke(
                Command(resume={"approved": True, "reason": "approved after reconnect"}),
                config=config,
            )
            artifact_id = completed["action_write"]["artifact_id"]
            saver.delete_thread(thread_id)
        assert artifact_id is not None
    finally:
        _cleanup(thread_id, artifact_id)


def _cleanup(thread_id: str, artifact_id: str | None) -> None:
    with psycopg.connect(DATABASE_URL) as connection:
        connection.execute(
            "DELETE FROM runtime.approval_decisions WHERE thread_id = %s", (thread_id,)
        )
        if artifact_id:
            connection.execute(
                "DELETE FROM runtime.mock_artifacts WHERE artifact_id = %s", (artifact_id,)
            )
