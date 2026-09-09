import os
from datetime import datetime, timezone
from uuid import uuid4

import psycopg

from app.config import Settings
from app.models.investigation import InvestigationTask, RequestedAction, TaskKind
from app.multi_agent.workflow import PostgresWorkflowWriter
from app.opportunity.scoring import OpportunityAssessment, RankedOpportunity


def test_approved_opportunity_is_written_as_its_own_mock_artifact_type() -> None:
    settings = Settings(
        database_url=os.getenv(
            "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
        )
    )
    suffix = uuid4().hex
    investigation_id = f"test:opportunity:{suffix}"
    thread_id = f"test:opportunity-thread:{suffix}"
    task = InvestigationTask(
        task_kind=TaskKind.opportunity_discovery,
        investigation_id=investigation_id,
        query="Validate a synthetic opportunity.",
        metric_key="task_completion_rate",
        observation_start=datetime(2026, 9, 1, tzinfo=timezone.utc),
        observation_end=datetime(2026, 9, 8, tzinfo=timezone.utc),
        comparison_start=datetime(2026, 8, 25, tzinfo=timezone.utc),
        comparison_end=datetime(2026, 9, 1, tzinfo=timezone.utc),
        requested_scope={"platform": ["web"]},
        requested_action=RequestedAction.draft_opportunity,
        data_snapshot_version="synthetic-phase6-test",
    )
    assessment = OpportunityAssessment(
        investigation_id=investigation_id,
        ranked_candidates=[
            RankedOpportunity(
                rank=1,
                candidate_id="candidate:1",
                title="Synthetic candidate",
                problem_statement="A measurable workflow friction.",
                score="0.7000",
                score_components={
                    "demand": "0.6000",
                    "behavior_friction": "0.8000",
                    "affected_reach": "0.5000",
                    "evidence_coverage": "1.0000",
                },
                disposition="validate",
                evidence_ids=["feedback:1", "behavior:1", "change:1"],
                evidence_gaps=[],
            )
        ],
        recommended_candidate_id="candidate:1",
        requires_human_approval=True,
        approval_reason_code="mock_opportunity_requires_owner_approval",
    )

    try:
        with psycopg.connect(settings.database_url) as connection:
            connection.execute(
                """
                INSERT INTO runtime.investigations (
                    task_kind, investigation_id, query, metric_key,
                    observation_start, observation_end,
                    comparison_start, comparison_end,
                    requested_scope, requested_action, data_snapshot_version
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    task.task_kind.value,
                    task.investigation_id,
                    task.query,
                    task.metric_key,
                    task.observation_start,
                    task.observation_end,
                    task.comparison_start,
                    task.comparison_end,
                    psycopg.types.json.Jsonb(task.requested_scope),
                    task.requested_action.value,
                    task.data_snapshot_version,
                ),
            )

        result = PostgresWorkflowWriter(settings).record_decision(
            thread_id=thread_id,
            task=task,
            report=assessment,
            approved=True,
            reason="approved synthetic validation",
        )

        with psycopg.connect(settings.database_url) as connection:
            row = connection.execute(
                """
                SELECT artifact_type, payload->>'recommended_candidate_id'
                FROM runtime.mock_artifacts
                WHERE artifact_id = %s
                """,
                (result["artifact_id"],),
            ).fetchone()
        assert row == ("mock_opportunity", "candidate:1")
    finally:
        with psycopg.connect(settings.database_url) as connection:
            connection.execute(
                "DELETE FROM runtime.approval_decisions WHERE thread_id = %s",
                (thread_id,),
            )
            connection.execute(
                "DELETE FROM runtime.mock_artifacts WHERE investigation_id = %s",
                (investigation_id,),
            )
            connection.execute(
                "DELETE FROM runtime.investigations WHERE investigation_id = %s",
                (investigation_id,),
            )
