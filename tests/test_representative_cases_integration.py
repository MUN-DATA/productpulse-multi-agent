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


def test_pp_g_002_localizes_post_3ds_samsung_failure(settings: Settings) -> None:
    evidence = BehaviorTool(BehaviorRepository(settings)).investigate(
        "investigation:pp-g-002"
    )
    by_id = {item.evidence_id: item for item in evidence}
    assert set(by_id) == {
        "behavior:funnel:002",
        "behavior:segment:002",
        "behavior:counter:002",
    }
    assert "relative_delta=-0.27777778" in by_id["behavior:segment:002"].summary
    assert "relative_delta=0E-8" in by_id["behavior:counter:002"].summary


def test_pp_g_002_preserves_callback_reports_and_timeline(settings: Settings) -> None:
    feedback = FeedbackTool(FeedbackRepository(settings)).investigate(
        "investigation:pp-g-002"
    )
    changes = ChangeTool(ChangeRepository(settings)).investigate(
        "investigation:pp-g-002"
    )
    feedback_by_id = {item.evidence_id: item for item in feedback}
    assert len(feedback_by_id["feedback:theme:002"].source_record_ids) == 3
    assert {item.evidence_id for item in changes} == {
        "change:release:002",
        "change:distractor:002",
    }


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


def test_pp_g_004_separates_loud_crash_from_retention_scope(settings: Settings) -> None:
    evidence = BehaviorTool(BehaviorRepository(settings)).investigate(
        "investigation:pp-g-004"
    )
    by_id = {item.evidence_id: item for item in evidence}
    assert set(by_id) == {
        "behavior:scope:004",
        "behavior:cohort:004",
        "behavior:counter:004",
    }
    assert "observed=0.02000000" in by_id["behavior:scope:004"].summary
    assert "relative_delta=-0.16666667" in by_id["behavior:cohort:004"].summary
    assert "relative_delta=0E-8" in by_id["behavior:counter:004"].summary


def test_pp_g_004_returns_real_crash_feedback_and_both_changes(
    settings: Settings,
) -> None:
    feedback = FeedbackTool(FeedbackRepository(settings)).investigate(
        "investigation:pp-g-004"
    )
    changes = ChangeTool(ChangeRepository(settings)).investigate(
        "investigation:pp-g-004"
    )
    assert [item.evidence_id for item in feedback] == ["feedback:theme:004"]
    assert len(feedback[0].source_record_ids) == 4
    assert {item.evidence_id for item in changes} == {
        "change:config:004",
        "change:distractor:004",
    }


def test_case_snapshots_do_not_mix(settings: Settings) -> None:
    case_001 = BehaviorTool(BehaviorRepository(settings)).investigate(
        "investigation:pp-g-001"
    )
    cases = [
        case_001,
        *[
            BehaviorTool(BehaviorRepository(settings)).investigate(
                f"investigation:pp-g-00{case_number}"
            )
            for case_number in range(2, 6)
        ],
    ]
    evidence_sets = [
        {item.evidence_id for item in case_evidence} for case_evidence in cases
    ]
    for index, left in enumerate(evidence_sets):
        for right in evidence_sets[index + 1 :]:
            assert left.isdisjoint(right)
