from __future__ import annotations

import os

import psycopg
import pytest

from app.config import Settings
from app.evaluation.golden import GoldenScoringRepository
from app.models.evidence import SourceType
from app.multi_agent.coordinator import CoordinatorPolicy
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.investigation import InvestigationRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


@pytest.mark.parametrize("index", range(1, 9))
def test_holdout_runtime_evidence_rebuilds_without_golden_access(index: int) -> None:
    settings = Settings(database_url=DATABASE_URL)
    investigation_id = f"investigation:pp-h-{index:03d}"
    task = InvestigationRepository(settings).get(investigation_id)
    golden = GoldenScoringRepository(settings).get_for_investigation(investigation_id)
    route = CoordinatorPolicy().route(task)

    available = {
        SourceType.behavior: BehaviorTool(BehaviorRepository(settings)).investigate(
            investigation_id
        ),
        SourceType.feedback: FeedbackTool(FeedbackRepository(settings)).investigate(
            investigation_id
        ),
        SourceType.change: ChangeTool(ChangeRepository(settings)).investigate(
            investigation_id
        ),
    }
    routed_ids = {
        item.evidence_id for source in route.sources for item in available[source]
    }

    assert task.data_snapshot_version == golden.data_snapshot_version
    assert route.sources == golden.required_sources
    assert set(golden.required_evidence_ids).issubset(routed_ids)
    assert available[SourceType.behavior]


def test_runtime_reader_cannot_read_holdout_truth() -> None:
    with psycopg.connect(DATABASE_URL) as connection:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("SET LOCAL ROLE productpulse_runtime_reader")
                connection.execute(
                    "SELECT gold_root_cause FROM evaluation.golden_cases "
                    "WHERE case_id = 'PP-H-001'"
                ).fetchone()
