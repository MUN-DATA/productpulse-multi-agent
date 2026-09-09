import os

import pytest

from app.config import Settings
from app.models.evidence import SourceType
from app.multi_agent.coordinator import CoordinatorPolicy
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.investigation import InvestigationRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev")


@pytest.fixture(scope="module")
def settings() -> Settings:
    value = Settings(database_url=DATABASE_URL)
    value.validate_database_target()
    return value


def test_pp_g_003_supports_event_alias_measurement_analysis(settings: Settings) -> None:
    evidence = BehaviorTool(BehaviorRepository(settings)).investigate("investigation:pp-g-003")
    assert {item.evidence_id for item in evidence} == {
        "behavior:event:003",
        "behavior:downstream:003",
    }
    event_evidence = next(item for item in evidence if item.evidence_id == "behavior:event:003")
    assert "relative_delta=0E-8" in event_evidence.summary
    assert event_evidence.provenance["observed_numerator_event"] == "onboarding_complete"
    assert event_evidence.provenance["comparison_numerator_event"] == "onboarding_completed"


def test_pp_g_003_returns_change_and_optional_feedback(settings: Settings) -> None:
    changes = ChangeTool(ChangeRepository(settings)).investigate("investigation:pp-g-003")
    feedback = FeedbackTool(FeedbackRepository(settings)).investigate("investigation:pp-g-003")
    assert [item.evidence_id for item in changes] == ["change:analytics:003"]
    assert [item.evidence_id for item in feedback] == ["feedback:distractor:003"]


def test_pp_g_002_localizes_post_3ds_samsung_failure(settings: Settings) -> None:
    evidence = BehaviorTool(BehaviorRepository(settings)).investigate("investigation:pp-g-002")
    by_id = {item.evidence_id: item for item in evidence}
    assert set(by_id) == {
        "behavior:funnel:002",
        "behavior:segment:002",
        "behavior:counter:002",
    }
    assert "relative_delta=-0.27777778" in by_id["behavior:segment:002"].summary
    assert "relative_delta=0E-8" in by_id["behavior:counter:002"].summary


def test_pp_g_002_preserves_callback_reports_and_timeline(settings: Settings) -> None:
    feedback = FeedbackTool(FeedbackRepository(settings)).investigate("investigation:pp-g-002")
    changes = ChangeTool(ChangeRepository(settings)).investigate("investigation:pp-g-002")
    feedback_by_id = {item.evidence_id: item for item in feedback}
    assert len(feedback_by_id["feedback:theme:002"].source_record_ids) == 3
    assert {item.evidence_id for item in changes} == {
        "change:release:002",
        "change:distractor:002",
    }


def test_pp_g_005_preserves_inconclusive_behavior_evidence(settings: Settings) -> None:
    evidence = BehaviorTool(BehaviorRepository(settings)).investigate("investigation:pp-g-005")
    assert {item.evidence_id for item in evidence} == {
        "behavior:segment:005",
        "behavior:funnel:005",
    }
    assert all("relative_delta=-0.09000000" in item.summary for item in evidence)
    assert any("exposure" in limitation for item in evidence for limitation in item.limitations)


def test_pp_g_005_returns_both_simultaneous_changes(settings: Settings) -> None:
    evidence = ChangeTool(ChangeRepository(settings)).investigate("investigation:pp-g-005")
    assert {item.evidence_id for item in evidence} == {
        "change:model:005",
        "change:filter:005",
    }
    assert all(any("exposure" in value for value in item.limitations) for item in evidence)


def test_pp_g_005_feedback_cannot_identify_changed_component(settings: Settings) -> None:
    evidence = FeedbackTool(FeedbackRepository(settings)).investigate("investigation:pp-g-005")
    assert [item.evidence_id for item in evidence] == ["feedback:theme:005"]
    assert len(evidence[0].source_record_ids) == 3
    assert any("cannot distinguish" in value for value in evidence[0].limitations)


def test_pp_g_004_separates_loud_crash_from_retention_scope(settings: Settings) -> None:
    evidence = BehaviorTool(BehaviorRepository(settings)).investigate("investigation:pp-g-004")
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
    feedback = FeedbackTool(FeedbackRepository(settings)).investigate("investigation:pp-g-004")
    changes = ChangeTool(ChangeRepository(settings)).investigate("investigation:pp-g-004")
    assert [item.evidence_id for item in feedback] == ["feedback:theme:004"]
    assert len(feedback[0].source_record_ids) == 4
    assert {item.evidence_id for item in changes} == {
        "change:config:004",
        "change:distractor:004",
    }


@pytest.mark.parametrize(
    ("case_number", "behavior_ids", "feedback_ids", "change_ids"),
    [
        (
            "006",
            {"behavior:funnel:006", "behavior:segment:006", "behavior:counter:006"},
            {"feedback:theme:006"},
            {"change:release:006"},
        ),
        (
            "007",
            {"behavior:funnel:007", "behavior:segment:007", "behavior:counter:007"},
            {"feedback:theme:007"},
            {"change:config:007"},
        ),
        (
            "008",
            {"behavior:event:008", "behavior:counter:008"},
            set(),
            {"change:analytics:008"},
        ),
        (
            "009",
            {"behavior:scope:009", "behavior:cohort:009", "behavior:counter:009"},
            {"feedback:theme:009"},
            {"change:config:009"},
        ),
        (
            "010",
            {"behavior:funnel:010", "behavior:segment:010"},
            {"feedback:theme:010"},
            {"change:ranking:010", "change:campaign:010"},
        ),
    ],
)
def test_phase5_expanded_cases_return_only_frozen_evidence(
    settings: Settings,
    case_number: str,
    behavior_ids: set[str],
    feedback_ids: set[str],
    change_ids: set[str],
) -> None:
    investigation_id = f"investigation:pp-g-{case_number}"

    behavior = BehaviorTool(BehaviorRepository(settings)).investigate(investigation_id)
    feedback = FeedbackTool(FeedbackRepository(settings)).investigate(investigation_id)
    changes = ChangeTool(ChangeRepository(settings)).investigate(investigation_id)

    assert {item.evidence_id for item in behavior} == behavior_ids
    assert {item.evidence_id for item in feedback} == feedback_ids
    assert {item.evidence_id for item in changes} == change_ids
    expected_snapshot = f"synthetic-v0.1-pp-g-{case_number}"
    assert all(
        item.provenance["data_snapshot_version"] == expected_snapshot
        for item in [*behavior, *feedback, *changes]
    )


def test_pp_g_010_preserves_insufficient_exposure_evidence(
    settings: Settings,
) -> None:
    behavior = BehaviorTool(BehaviorRepository(settings)).investigate("investigation:pp-g-010")
    changes = ChangeTool(ChangeRepository(settings)).investigate("investigation:pp-g-010")

    assert all(item.limitations for item in behavior)
    assert any("join" in value for item in behavior for value in item.limitations)
    assert all(any("lacks" in value for value in item.limitations) for item in changes)


@pytest.mark.parametrize(
    ("case_number", "behavior_ids", "feedback_ids", "change_ids"),
    [
        ("011", {"behavior:funnel:011", "behavior:counter:011"}, set(), {"change:release:011"}),
        (
            "012",
            {"behavior:segment:012", "behavior:counter:012"},
            {"feedback:theme:012"},
            {"change:incident:012"},
        ),
        (
            "013",
            {"behavior:segment:013", "behavior:counter:013"},
            {"feedback:theme:013"},
            {"change:release:013"},
        ),
        ("014", {"behavior:cohort:014", "behavior:counter:014"}, set(), {"change:config:014"}),
        (
            "015",
            {"behavior:segment:015", "behavior:counter:015"},
            {"feedback:theme:015"},
            {"change:incident:015"},
        ),
        (
            "016",
            {"behavior:overall:016", "behavior:segment:016"},
            {"feedback:theme:016"},
            {"change:flag:016"},
        ),
        (
            "017",
            {"behavior:segment:017", "behavior:counter:017"},
            {"feedback:theme:017"},
            {"change:incident:017"},
        ),
        ("018", {"behavior:counter:018"}, {"feedback:theme:018"}, {"change:release:018"}),
        (
            "019",
            {"behavior:segment:019", "behavior:counter:019"},
            {"feedback:theme:019"},
            {"change:release:019", "change:flag:019"},
        ),
        ("020", {"behavior:funnel:020", "behavior:counter:020"}, set(), set()),
    ],
)
def test_phase5_second_expansion_returns_only_frozen_evidence(
    settings: Settings,
    case_number: str,
    behavior_ids: set[str],
    feedback_ids: set[str],
    change_ids: set[str],
) -> None:
    investigation_id = f"investigation:pp-g-{case_number}"
    behavior = BehaviorTool(BehaviorRepository(settings)).investigate(investigation_id)
    feedback = FeedbackTool(FeedbackRepository(settings)).investigate(investigation_id)
    changes = ChangeTool(ChangeRepository(settings)).investigate(investigation_id)

    assert {item.evidence_id for item in behavior} == behavior_ids
    assert {item.evidence_id for item in feedback} == feedback_ids
    assert {item.evidence_id for item in changes} == change_ids
    snapshot = f"synthetic-v0.1-pp-g-{case_number}"
    assert all(
        item.provenance["data_snapshot_version"] == snapshot
        for item in [*behavior, *feedback, *changes]
    )


def test_pp_g_018_preserves_event_time_before_collection_time(
    settings: Settings,
) -> None:
    feedback = FeedbackTool(FeedbackRepository(settings)).investigate("investigation:pp-g-018")
    release = ChangeTool(ChangeRepository(settings)).investigate("investigation:pp-g-018")[0]

    assert feedback[0].observed_end < release.observed_start
    assert feedback[0].collected_at > release.observed_start


@pytest.mark.parametrize(
    ("case_number", "expected_sources"),
    [
        ("011", {SourceType.behavior, SourceType.change}),
        ("012", {SourceType.behavior, SourceType.feedback, SourceType.change}),
        ("013", {SourceType.behavior, SourceType.feedback, SourceType.change}),
        ("014", {SourceType.behavior, SourceType.change}),
        ("015", {SourceType.behavior, SourceType.feedback, SourceType.change}),
        ("016", {SourceType.behavior, SourceType.feedback, SourceType.change}),
        ("017", {SourceType.behavior, SourceType.feedback, SourceType.change}),
        ("018", {SourceType.behavior, SourceType.feedback, SourceType.change}),
        ("019", {SourceType.behavior, SourceType.feedback, SourceType.change}),
        ("020", {SourceType.behavior}),
    ],
)
def test_second_expansion_public_tasks_route_all_required_sources(
    settings: Settings,
    case_number: str,
    expected_sources: set[SourceType],
) -> None:
    task = InvestigationRepository(settings).get(
        f"investigation:pp-g-{case_number}"
    )
    decision = CoordinatorPolicy().route(task)

    assert set(decision.sources) == expected_sources


def test_case_snapshots_do_not_mix(settings: Settings) -> None:
    case_001 = BehaviorTool(BehaviorRepository(settings)).investigate("investigation:pp-g-001")
    cases = [
        case_001,
        *[
            BehaviorTool(BehaviorRepository(settings)).investigate(
                f"investigation:pp-g-{case_number:03d}"
            )
            for case_number in range(2, 21)
        ],
    ]
    evidence_sets = [{item.evidence_id for item in case_evidence} for case_evidence in cases]
    for index, left in enumerate(evidence_sets):
        for right in evidence_sets[index + 1 :]:
            assert left.isdisjoint(right)
