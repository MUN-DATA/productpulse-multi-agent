import pytest

from app.models.investigation import RequestedAction
from app.multi_agent.approval_policy import (
    APPROVAL_POLICY_VERSION,
    decide_approval,
)


@pytest.mark.parametrize("action_ready", [True, False])
def test_diagnose_only_never_requires_approval(action_ready: bool) -> None:
    decision = decide_approval(
        RequestedAction.diagnose_only,
        action_ready=action_ready,
    )

    assert decision.requires_human_approval is False
    assert decision.reason_code == "read_only_diagnosis"


@pytest.mark.parametrize("action_ready", [True, False])
def test_mock_issue_always_enters_owner_approval(action_ready: bool) -> None:
    decision = decide_approval(
        RequestedAction.draft_issue,
        action_ready=action_ready,
        has_blocking_gap=True,
    )

    assert decision.requires_human_approval is True
    assert decision.reason_code == "mock_issue_requires_owner_approval"
    assert decision.policy_version == APPROVAL_POLICY_VERSION


def test_experiment_waits_for_blocking_gap() -> None:
    decision = decide_approval(
        RequestedAction.draft_experiment,
        action_ready=True,
        has_blocking_gap=True,
    )

    assert decision.requires_human_approval is False
    assert decision.reason_code == "blocking_evidence_gap"


def test_ready_experiment_requires_approval() -> None:
    decision = decide_approval(
        RequestedAction.draft_experiment,
        action_ready=True,
        draft_complete=True,
    )

    assert decision.requires_human_approval is True
    assert decision.reason_code == "mock_experiment_requires_owner_approval"


def test_complete_experiment_ignores_advisory_action_ready_false() -> None:
    decision = decide_approval(
        RequestedAction.draft_experiment,
        action_ready=False,
        draft_complete=True,
    )

    assert decision.requires_human_approval is True
    assert decision.reason_code == "mock_experiment_requires_owner_approval"


def test_incomplete_experiment_does_not_enter_approval() -> None:
    decision = decide_approval(
        RequestedAction.draft_experiment,
        action_ready=True,
        draft_complete=False,
    )

    assert decision.requires_human_approval is False
    assert decision.reason_code == "experiment_draft_incomplete"


@pytest.mark.parametrize(
    ("requested_action", "ready_reason", "not_ready_reason"),
    [
        (
            RequestedAction.draft_opportunity,
            "mock_opportunity_requires_owner_approval",
            "opportunity_below_validation_gate",
        ),
        (
            RequestedAction.draft_release_checklist,
            "mock_release_checklist_requires_owner_approval",
            "release_checklist_incomplete",
        ),
    ],
)
def test_phase6_mock_artifacts_require_a_deterministically_ready_draft(
    requested_action: RequestedAction,
    ready_reason: str,
    not_ready_reason: str,
) -> None:
    ready = decide_approval(
        requested_action,
        action_ready=True,
        has_blocking_gap=True,
    )
    not_ready = decide_approval(requested_action, action_ready=False)

    assert ready.requires_human_approval is True
    assert ready.reason_code == ready_reason
    assert not_ready.requires_human_approval is False
    assert not_ready.reason_code == not_ready_reason
