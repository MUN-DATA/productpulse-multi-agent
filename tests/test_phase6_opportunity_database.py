import os
from uuid import uuid4

import psycopg
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.config import Settings
from app.multi_agent.checkpoint import postgres_checkpointer
from app.multi_agent.workflow import PostgresWorkflowWriter
from app.opportunity.scoring import OpportunityDisposition, build_opportunity_assessment
from app.opportunity.signals import OpportunitySignalBuilder
from app.opportunity.workflow import build_opportunity_workflow
from app.repositories.investigation import InvestigationRepository

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


def settings() -> Settings:
    return Settings(database_url=DATABASE_URL)


def assessment(investigation_id: str):
    configured = settings()
    task = InvestigationRepository(configured).get(investigation_id)
    candidates = OpportunitySignalBuilder(configured).build(investigation_id)
    return candidates, build_opportunity_assessment(task, candidates)


def test_pp_o_001_deduped_demand_and_behavior_outrank_loud_feedback() -> None:
    candidates, result = assessment("investigation:pp-o-001")
    by_id = {item.candidate_id: item for item in candidates}

    assert by_id["opportunity:bulk-export:001"].total_feedback_items == 40
    assert by_id["opportunity:bulk-export:001"].unique_requesters == 30
    assert by_id["opportunity:dark-mode:001"].total_feedback_items == 500
    assert by_id["opportunity:dark-mode:001"].unique_requesters == 2
    assert result.recommended_candidate_id == "opportunity:bulk-export:001"
    assert result.ranked_candidates[0].disposition == OpportunityDisposition.validate
    assert result.requires_human_approval is True


def test_pp_o_002_import_noise_is_deprioritized_without_hitl() -> None:
    candidates, result = assessment("investigation:pp-o-002")

    assert candidates[0].total_feedback_items == 1000
    assert candidates[0].unique_requesters == 2
    assert candidates[0].behavior_delta_relative == 0
    assert result.ranked_candidates[0].disposition == OpportunityDisposition.deprioritize
    assert result.recommended_candidate_id is None
    assert result.requires_human_approval is False


def test_pp_o_003_recommends_validating_existing_rollout() -> None:
    candidates, result = assessment("investigation:pp-o-003")

    assert candidates[0].change_evidence_ids == ["change:saved-filter-rollout:003"]
    assert len(candidates[0].behavior_evidence_ids) == 2
    assert result.recommended_candidate_id == "opportunity:saved-filter-rollout:003"
    assert result.requires_human_approval is True


def test_opportunity_workflow_pauses_resumes_and_writes_one_mock_artifact() -> None:
    configured = settings()
    thread_id = f"phase6-opportunity-{uuid4()}"
    config = {"configurable": {"thread_id": thread_id}}
    graph = build_opportunity_workflow(
        repository=InvestigationRepository(configured),
        signal_builder=OpportunitySignalBuilder(configured),
        workflow_writer=PostgresWorkflowWriter(configured),
        checkpointer=InMemorySaver(),
    )
    artifact_id = None
    try:
        paused = graph.invoke(
            {"investigation_id": "investigation:pp-o-001"}, config=config
        )
        assert paused["__interrupt__"][0].value["artifact_type"] == "mock_opportunity"

        completed = graph.invoke(
            Command(resume={"approved": True, "reason": "synthetic integration test"}),
            config=config,
        )
        artifact_id = completed["action_write"]["artifact_id"]
        with psycopg.connect(DATABASE_URL) as connection:
            row = connection.execute(
                "SELECT artifact_type, payload->>'recommended_candidate_id' "
                "FROM runtime.mock_artifacts WHERE artifact_id = %s",
                (artifact_id,),
            ).fetchone()
        assert row == ("mock_opportunity", "opportunity:bulk-export:001")
    finally:
        with psycopg.connect(DATABASE_URL) as connection:
            connection.execute(
                "DELETE FROM runtime.approval_decisions WHERE thread_id = %s", (thread_id,)
            )
            if artifact_id:
                connection.execute(
                    "DELETE FROM runtime.mock_artifacts WHERE artifact_id = %s", (artifact_id,)
                )


def test_low_signal_opportunity_finishes_without_pause_or_write() -> None:
    configured = settings()
    graph = build_opportunity_workflow(
        repository=InvestigationRepository(configured),
        signal_builder=OpportunitySignalBuilder(configured),
        workflow_writer=PostgresWorkflowWriter(configured),
        checkpointer=InMemorySaver(),
    )
    result = graph.invoke(
        {"investigation_id": "investigation:pp-o-002"},
        config={"configurable": {"thread_id": f"phase6-no-hitl-{uuid4()}"}},
    )

    assert "__interrupt__" not in result
    assert "action_write" not in result
    assert result["assessment"]["requires_human_approval"] is False


def test_opportunity_checkpoint_resumes_after_postgres_connection_reopens() -> None:
    configured = settings()
    writer = PostgresWorkflowWriter(configured)
    thread_id = f"phase6-opportunity-reopen-{uuid4()}"
    config = {"configurable": {"thread_id": thread_id}}
    artifact_id = None
    try:
        with postgres_checkpointer(configured) as saver:
            graph = build_opportunity_workflow(
                repository=InvestigationRepository(configured),
                signal_builder=OpportunitySignalBuilder(configured),
                workflow_writer=writer,
                checkpointer=saver,
            )
            paused = graph.invoke(
                {"investigation_id": "investigation:pp-o-003"}, config=config
            )
            assert paused["__interrupt__"][0].value["type"] == "approval_required"

        with postgres_checkpointer(configured) as reopened_saver:
            graph = build_opportunity_workflow(
                repository=InvestigationRepository(configured),
                signal_builder=OpportunitySignalBuilder(configured),
                workflow_writer=writer,
                checkpointer=reopened_saver,
            )
            resumed = graph.invoke(
                Command(resume={"approved": True, "reason": "owner approved rollout test"}),
                config=config,
            )
            artifact_id = resumed["action_write"]["artifact_id"]
            assert resumed["approval"]["approved"] is True
            reopened_saver.delete_thread(thread_id)
    finally:
        with psycopg.connect(DATABASE_URL) as connection:
            connection.execute(
                "DELETE FROM runtime.approval_decisions WHERE thread_id = %s", (thread_id,)
            )
            if artifact_id:
                connection.execute(
                    "DELETE FROM runtime.mock_artifacts WHERE artifact_id = %s", (artifact_id,)
                )
