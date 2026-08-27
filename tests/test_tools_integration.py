import os

import psycopg
import pytest

from app.config import Settings
from app.db import runtime_connection
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


@pytest.fixture(scope="module")
def settings() -> Settings:
    value = Settings(database_url=DATABASE_URL)
    value.validate_database_target()
    return value


def test_behavior_tool_returns_structured_evidence(settings: Settings) -> None:
    evidence = BehaviorTool(BehaviorRepository(settings)).investigate(
        "investigation:pp-g-001"
    )
    assert {item.evidence_id for item in evidence} == {
        "behavior:funnel:001",
        "behavior:segment:001",
        "behavior:counter:001",
    }
    segment = next(item for item in evidence if item.evidence_id == "behavior:segment:001")
    assert "relative_delta=-0.12000000" in segment.summary


def test_behavior_repository_counts_event_level_data(settings: Settings) -> None:
    rows = BehaviorRepository(settings).list_for_investigation(
        "investigation:pp-g-001"
    )
    funnel = next(row for row in rows if row["observation_id"] == "behavior:funnel:001")
    assert (funnel["numerator"], funnel["denominator"]) == (6800, 10000)
    assert (funnel["comparison_numerator"], funnel["comparison_denominator"]) == (
        8000,
        10000,
    )


def test_feedback_tool_preserves_raw_ids(settings: Settings) -> None:
    evidence = FeedbackTool(FeedbackRepository(settings)).investigate(
        "investigation:pp-g-001"
    )
    assert {item.evidence_id for item in evidence} == {
        "feedback:theme:001",
        "feedback:distractor:001",
    }
    theme = next(item for item in evidence if item.evidence_id == "feedback:theme:001")
    assert len(theme.source_record_ids) == 4


def test_change_tool_returns_timeline_evidence(settings: Settings) -> None:
    evidence = ChangeTool(ChangeRepository(settings)).investigate(
        "investigation:pp-g-001"
    )
    assert {item.evidence_id for item in evidence} == {
        "change:flag:001",
        "change:distractor:001",
    }


def test_runtime_connection_is_read_only(settings: Settings) -> None:
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        with runtime_connection(settings) as connection:
            connection.execute(
                "UPDATE runtime.investigations SET release_hint = release_hint "
                "WHERE investigation_id = 'investigation:pp-g-001'"
            )


def test_runtime_role_cannot_read_golden_truth(settings: Settings) -> None:
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with runtime_connection(settings) as connection:
            connection.execute("SELECT gold_root_cause FROM evaluation.golden_cases")
