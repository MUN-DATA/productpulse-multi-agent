import os
from datetime import datetime, timezone
from uuid import uuid4

import psycopg
import pytest

from app.baseline.budget import BudgetTracker, RunBudget
from app.config import Settings
from app.observability.trace import PostgresTraceRepository, StepTrace


def test_postgres_trace_repository_persists_and_finishes_run() -> None:
    settings = Settings(
        database_url=os.getenv(
            "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
        )
    )
    repository = PostgresTraceRepository(settings)
    run_id = f"test:trace:{uuid4()}"
    started_at = datetime.now(timezone.utc)
    tracker = BudgetTracker(RunBudget())
    step_index = tracker.reserve_step()

    try:
        repository.start_run(
            run_id=run_id,
            investigation_id="investigation:pp-g-003",
            model_name="scripted-offline-test-model",
            prompt_version="single-agent-v0.1",
            budget=tracker.budget,
            started_at=started_at,
            is_dry_run=True,
        )
        repository.record_step(
            StepTrace(
                step_id=f"{run_id}:step:{step_index}",
                run_id=run_id,
                step_index=step_index,
                step_kind="model",
                step_name="select_tools",
                status="completed",
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
                latency_ms=0,
                input_summary={"investigation_id": "investigation:pp-g-003"},
                output_summary={"selected_sources": ["behavior", "change"]},
            )
        )
        repository.finish_run(
            run_id=run_id,
            status="completed",
            completed_at=datetime.now(timezone.utc),
            tracker=tracker,
            selected_sources=["behavior", "change"],
            report=None,
            error=None,
        )

        with psycopg.connect(settings.database_url) as connection:
            run = connection.execute(
                """
                SELECT status, used_steps, selected_sources, is_dry_run
                FROM runtime.agent_runs
                WHERE run_id = %s
                """,
                (run_id,),
            ).fetchone()
            step_count = connection.execute(
                "SELECT count(*) FROM runtime.agent_steps WHERE run_id = %s",
                (run_id,),
            ).fetchone()[0]

        assert run == ("completed", 1, ["behavior", "change"], True)
        assert step_count == 1
    finally:
        with psycopg.connect(settings.database_url) as connection:
            connection.execute(
                "DELETE FROM runtime.agent_runs WHERE run_id = %s",
                (run_id,),
            )


@pytest.mark.parametrize("approach", ["direct_llm", "no_reviewer"])
def test_phase5_approaches_have_distinct_trace_identity(approach: str) -> None:
    settings = Settings(
        database_url=os.getenv(
            "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
        )
    )
    repository = PostgresTraceRepository(settings, approach=approach)
    run_id = f"test:trace:{approach}:{uuid4()}"
    started_at = datetime.now(timezone.utc)
    tracker = BudgetTracker(RunBudget())

    try:
        repository.start_run(
            run_id,
            "investigation:pp-g-003",
            "scripted-offline-test-model",
            "phase5-test",
            tracker.budget,
            started_at,
            True,
        )
        repository.finish_run(
            run_id,
            "completed",
            datetime.now(timezone.utc),
            tracker,
            [],
            None,
            None,
        )

        with psycopg.connect(settings.database_url) as connection:
            stored_approach = connection.execute(
                "SELECT approach FROM runtime.agent_runs WHERE run_id = %s",
                (run_id,),
            ).fetchone()[0]
        assert stored_approach == approach
    finally:
        with psycopg.connect(settings.database_url) as connection:
            connection.execute(
                "DELETE FROM runtime.agent_runs WHERE run_id = %s",
                (run_id,),
            )
