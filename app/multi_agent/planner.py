from __future__ import annotations

from app.models.diagnosis import DiagnosisReport, RootCauseHypothesis, ValidationPlan
from app.models.investigation import InvestigationTask
from app.multi_agent.approval_policy import decide_approval, experiment_draft_is_complete
from app.multi_agent.review import (
    HypothesisRelationship,
    MetricAlignment,
    ReviewDraft,
    ReviewHypothesis,
    ScopeAlignment,
)

_RELATIONSHIP_PRIORITY = {
    HypothesisRelationship.primary_candidate: 0,
    HypothesisRelationship.contributing_issue: 1,
    HypothesisRelationship.alternative: 2,
    HypothesisRelationship.unlikely: 3,
}
_SCOPE_PRIORITY = {
    ScopeAlignment.full: 0,
    ScopeAlignment.partial: 1,
    ScopeAlignment.unknown: 2,
    ScopeAlignment.mismatch: 3,
}
_METRIC_PRIORITY = {
    MetricAlignment.direct: 0,
    MetricAlignment.indirect: 1,
    MetricAlignment.unknown: 2,
    MetricAlignment.none: 3,
}


def rank_review_hypotheses(
    hypotheses: list[ReviewHypothesis],
) -> list[ReviewHypothesis]:
    """Rank by primary-anomaly explanatory power, never by salience alone."""

    return sorted(
        hypotheses,
        key=lambda item: (
            _RELATIONSHIP_PRIORITY[item.relationship_to_primary_anomaly],
            _METRIC_PRIORITY[item.metric_alignment],
            _SCOPE_PRIORITY[item.scope_alignment],
        ),
    )


def _public_hypothesis(item: ReviewHypothesis) -> RootCauseHypothesis:
    return RootCauseHypothesis(
        hypothesis_id=item.hypothesis_id,
        statement=item.statement,
        confidence=item.confidence,
        supporting_evidence_ids=item.supporting_evidence_ids,
        contradicting_evidence_ids=item.contradicting_evidence_ids,
        information_gaps=item.information_gaps,
    )


class ExperimentPlanner:
    """Deterministic approval and completeness boundary around a reviewed draft."""

    def plan(self, task: InvestigationTask, review: ReviewDraft) -> DiagnosisReport:
        has_blocking_gap = any(
            request.blocks_requested_action for request in review.follow_up_requests
        )
        approval = decide_approval(
            task.requested_action,
            action_ready=review.action_ready,
            has_blocking_gap=has_blocking_gap,
            # The Reviewer path has an explicit follow-up lifecycle. A Reviewer
            # that remains not-ready after the bounded follow-up is exhausted is
            # treated as an unresolved blocker, unlike the No-Reviewer advisory
            # flag that triggered PP-ISSUE-024.
            draft_complete=review.action_ready
            and experiment_draft_is_complete(
                target_scope=review.validation_intent.target_scope,
                primary_metrics=review.validation_intent.primary_metrics,
                guardrail_metrics=review.validation_intent.guardrail_metrics,
                risks=review.validation_intent.risks,
                stop_conditions=review.validation_intent.stop_conditions,
                rollback_conditions=review.validation_intent.rollback_conditions,
            ),
        )
        intent = review.validation_intent
        return DiagnosisReport(
            investigation_id=task.investigation_id,
            anomaly_summary=review.anomaly_summary,
            affected_scope=review.affected_scope,
            hypotheses=[
                _public_hypothesis(item)
                for item in rank_review_hypotheses(review.hypotheses)
            ],
            known_facts=review.known_facts,
            unknowns=review.unknowns,
            validation_plan=ValidationPlan(
                recommended_action=intent.recommended_action,
                target_scope=intent.target_scope,
                primary_metrics=intent.primary_metrics,
                guardrail_metrics=intent.guardrail_metrics,
                risks=intent.risks,
                stop_conditions=intent.stop_conditions,
                rollback_conditions=intent.rollback_conditions,
            ),
            requires_human_approval=approval.requires_human_approval,
        )
