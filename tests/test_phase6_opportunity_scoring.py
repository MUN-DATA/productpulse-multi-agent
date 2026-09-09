from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.models.investigation import InvestigationTask, RequestedAction, TaskKind
from app.opportunity.scoring import (
    OpportunityCandidateInput,
    OpportunityDisposition,
    build_opportunity_assessment,
    rank_opportunities,
)


def candidate(
    candidate_id: str,
    *,
    feedback_items: int,
    unique_requesters: int,
    affected_sessions: int,
    eligible_sessions: int = 1000,
    delta: str | None,
    behavior: bool,
    change: bool = True,
) -> OpportunityCandidateInput:
    return OpportunityCandidateInput(
        candidate_id=candidate_id,
        title=f"Candidate {candidate_id}",
        problem_statement="A synthetic user problem requiring validation.",
        total_feedback_items=feedback_items,
        unique_requesters=unique_requesters,
        affected_sessions=affected_sessions,
        eligible_sessions=eligible_sessions,
        behavior_delta_relative=Decimal(delta) if delta is not None else None,
        feedback_evidence_ids=[f"feedback:{candidate_id}"],
        behavior_evidence_ids=[f"behavior:{candidate_id}"] if behavior else [],
        change_evidence_ids=[f"change:{candidate_id}"] if change else [],
        evidence_gaps=[],
    )


def opportunity_task() -> InvestigationTask:
    return InvestigationTask(
        task_kind=TaskKind.opportunity_discovery,
        investigation_id="opportunity:synthetic-001",
        query="Which feedback-backed opportunity should be validated first?",
        metric_key="task_completion_rate",
        observation_start=datetime(2026, 9, 1, tzinfo=timezone.utc),
        observation_end=datetime(2026, 9, 8, tzinfo=timezone.utc),
        comparison_start=datetime(2026, 8, 25, tzinfo=timezone.utc),
        comparison_end=datetime(2026, 9, 1, tzinfo=timezone.utc),
        requested_scope={"platform": ["web"]},
        requested_action=RequestedAction.draft_opportunity,
        data_snapshot_version="synthetic-opportunity-v0.1",
    )


def test_measurable_friction_outranks_loud_feedback_without_behavior_support() -> None:
    loud_request = candidate(
        "loud",
        feedback_items=500,
        unique_requesters=50,
        affected_sessions=50,
        delta=None,
        behavior=False,
        change=False,
    )
    supported_request = candidate(
        "supported",
        feedback_items=40,
        unique_requesters=30,
        affected_sessions=500,
        delta="-0.20",
        behavior=True,
    )

    ranked = rank_opportunities([loud_request, supported_request])

    assert [item.candidate_id for item in ranked] == ["supported", "loud"]
    assert ranked[0].disposition == OpportunityDisposition.validate
    assert ranked[1].disposition == OpportunityDisposition.deprioritize


def test_deduplicated_requesters_prevent_raw_feedback_volume_from_gaming_score() -> None:
    duplicated = candidate(
        "duplicated",
        feedback_items=1000,
        unique_requesters=2,
        affected_sessions=100,
        delta="-0.05",
        behavior=True,
    )
    organic = candidate(
        "organic",
        feedback_items=25,
        unique_requesters=25,
        affected_sessions=300,
        delta="-0.10",
        behavior=True,
    )

    ranked = rank_opportunities([duplicated, organic])

    assert ranked[0].candidate_id == "organic"


def test_behavior_delta_requires_traceable_behavior_evidence() -> None:
    with pytest.raises(ValueError, match="behavior delta requires"):
        candidate(
            "invalid",
            feedback_items=10,
            unique_requesters=10,
            affected_sessions=100,
            delta="-0.10",
            behavior=False,
        )


def test_duplicate_candidate_ids_are_rejected() -> None:
    item = candidate(
        "same",
        feedback_items=10,
        unique_requesters=10,
        affected_sessions=100,
        delta="-0.10",
        behavior=True,
    )

    with pytest.raises(ValueError, match="must be unique"):
        rank_opportunities([item, item])


def test_supported_candidate_creates_approval_gated_opportunity_draft() -> None:
    supported = candidate(
        "supported",
        feedback_items=40,
        unique_requesters=30,
        affected_sessions=500,
        delta="-0.20",
        behavior=True,
    )

    assessment = build_opportunity_assessment(opportunity_task(), [supported])

    assert assessment.recommended_candidate_id == "supported"
    assert assessment.requires_human_approval is True
    assert assessment.approval_reason_code == "mock_opportunity_requires_owner_approval"


def test_feedback_only_candidate_does_not_create_an_opportunity_draft() -> None:
    feedback_only = candidate(
        "feedback-only",
        feedback_items=500,
        unique_requesters=50,
        affected_sessions=50,
        delta=None,
        behavior=False,
        change=False,
    )

    assessment = build_opportunity_assessment(opportunity_task(), [feedback_only])

    assert assessment.recommended_candidate_id is None
    assert assessment.requires_human_approval is False
    assert assessment.approval_reason_code == "opportunity_below_validation_gate"
