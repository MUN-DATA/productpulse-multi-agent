from __future__ import annotations

import os
from uuid import uuid4

import pytest

from app.config import Settings
from app.multi_agent.checkpoint import postgres_checkpointer
from app.multi_agent.runtime import build_default_investigation_graph

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


@pytest.fixture(scope="module")
def settings() -> Settings:
    value = Settings(database_url=DATABASE_URL)
    value.validate_database_target()
    return value


@pytest.mark.parametrize(
    ("case_number", "minimum_evidence_count"),
    [("001", 7), ("003", 4), ("005", 5)],
)
def test_representative_cases_run_end_to_end_with_postgres_checkpoint(
    settings: Settings,
    case_number: str,
    minimum_evidence_count: int,
) -> None:
    thread_id = f"phase3-integration-{case_number}-{uuid4()}"
    investigation_id = f"investigation:pp-g-{case_number}"

    with postgres_checkpointer(settings) as saver:
        graph = build_default_investigation_graph(settings, checkpointer=saver)
        try:
            result = graph.invoke(
                {"investigation_id": investigation_id},
                config={
                    "configurable": {"thread_id": thread_id},
                    "max_concurrency": 3,
                    "recursion_limit": 10,
                },
            )
            snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})

            assert result["status"] == "completed"
            assert result["routed_sources"] == ["behavior", "feedback", "change"]
            assert len(result["evidence"]) >= minimum_evidence_count
            assert result["failures"] == []
            assert snapshot.values["status"] == "completed"
            assert snapshot.values["investigation_id"] == investigation_id
        finally:
            saver.delete_thread(thread_id)
