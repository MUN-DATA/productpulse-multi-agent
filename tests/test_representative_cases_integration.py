import os

import pytest

from app.config import Settings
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


def test_pp_g_003_supports_event_alias_measurement_analysis(settings: Settings) -> None:
    evidence = BehaviorTool(BehaviorRepository(settings)).investigate(
        "investigation:pp-g-003"
    )
    assert {item.evidence_id for item in evidence} == {
        "behavior:event:003",
        "behavior:downstream:003",
    }
    event_evidence = next(
        item for item in evidence if item.evidence_id == "behavior:event:003"
    )
    assert "relative_delta=0E-8" in event_evidence.summary
    assert event_evidence.provenance["observed_numerator_event"] == "onboarding_complete"
    assert (
        event_evidence.provenance["comparison_numerator_event"]
        == "onboarding_completed"
    )


def test_pp_g_003_returns_change_and_optional_feedback(settings: Settings) -> None:
    changes = ChangeTool(ChangeRepository(settings)).investigate(
        "investigation:pp-g-003"
    )
    feedback = FeedbackTool(FeedbackRepository(settings)).investigate(
        "investigation:pp-g-003"
    )
    assert [item.evidence_id for item in changes] == ["change:analytics:003"]
    assert [item.evidence_id for item in feedback] == ["feedback:distractor:003"]


def test_pp_g_005_preserves_inconclusive_behavior_evidence(settings: Settings) -> None:
    evidence = BehaviorTool(BehaviorRepository(settings)).investigate(
        "investigation:pp-g-005"
    )
    assert {item.evidence_id for item in evidence} == {
        "behavior:segment:005",
        "behavior:funnel:005",
    }
    assert all("relative_delta=-0.09000000" in item.summary for item in evidence)
    assert any("exposure" in limitation for item in evidence for limitation in item.limitations)


def test_pp_g_005_returns_both_simultaneous_changes(settings: Settings) -> None:
    evidence = ChangeTool(ChangeRepository(settings)).investigate(
        "investigation:pp-g-005"
    )
    assert {item.evidence_id for item in evidence} == {
        "change:model:005",
        "change:filter:005",
    }
    assert all(any("exposure" in value for value in item.limitations) for item in evidence)


def test_pp_g_005_feedback_cannot_identify_changed_component(settings: Settings) -> None:
    evidence = FeedbackTool(FeedbackRepository(settings)).investigate(
        "investigation:pp-g-005"
    )
    assert [item.evidence_id for item in evidence] == ["feedback:theme:005"]
    assert len(evidence[0].source_record_ids) == 3
    assert any("cannot distinguish" in value for value in evidence[0].limitations)


def test_case_snapshots_do_not_mix(settings: Settings) -> None:
    case_001 = BehaviorTool(BehaviorRepository(settings)).investigate(
        "investigation:pp-g-001"
    )
    case_003 = BehaviorTool(BehaviorRepository(settings)).investigate(
        "investigation:pp-g-003"
    )
    case_005 = BehaviorTool(BehaviorRepository(settings)).investigate(
        "investigation:pp-g-005"
    )
    assert {item.evidence_id for item in case_001}.isdisjoint(
        {item.evidence_id for item in case_003}
    )
    assert {item.evidence_id for item in case_001}.isdisjoint(
        {item.evidence_id for item in case_005}
    )
    assert {item.evidence_id for item in case_003}.isdisjoint(
        {item.evidence_id for item in case_005}
    )
