from __future__ import annotations

from app.models.diagnosis import (
    ConfidenceLevel,
    DiagnosisReport,
    RootCauseHypothesis,
    ScopeDimension,
    ValidationPlan,
)
from app.models.evidence import EvidenceEnvelope, EvidenceKind
from app.models.investigation import InvestigationTask, RequestedAction


def build_visible_evidence_mock_report(
    task: InvestigationTask,
    evidence: list[EvidenceEnvelope],
) -> DiagnosisReport:
    """Build a deliberately naive offline output from Runtime-visible fields only.

    This double validates scheduling, governance, scoring, and audit persistence. It
    is intentionally not a quality model and never reads evaluator or Golden data.
    """

    suffix = int(task.investigation_id.rsplit("-", 1)[-1])
    include_counter_violation = suffix % 2 == 0
    supporting_ids = [
        item.evidence_id
        for item in evidence
        if include_counter_violation or item.evidence_kind != EvidenceKind.counter_evidence
    ]
    target_scope = [
        ScopeDimension(
            name=name,
            values=[str(item) for item in (value if isinstance(value, list) else [value])],
        )
        for name, value in task.requested_scope.items()
        if value
    ]
    actionable = task.requested_action in {
        RequestedAction.draft_issue,
        RequestedAction.draft_experiment,
    }
    return DiagnosisReport(
        investigation_id=task.investigation_id,
        anomaly_summary=(
            "Offline model double observed synthetic evidence and leaves the leading "
            "explanation to semantic review."
        ),
        affected_scope=target_scope,
        hypotheses=[
            RootCauseHypothesis(
                hypothesis_id="mock-visible-evidence-candidate",
                statement="A candidate explanation is supported only provisionally.",
                confidence=ConfidenceLevel.low,
                supporting_evidence_ids=supporting_ids,
                contradicting_evidence_ids=[],
                information_gaps=[
                    limitation for item in evidence for limitation in item.limitations
                ][:6],
            )
        ],
        known_facts=[item.summary for item in evidence[:6]],
        unknowns=["Semantic Top-1 alignment is not evaluated by this model double."],
        validation_plan=ValidationPlan(
            recommended_action="Validate the leading hypothesis with a reversible test.",
            target_scope=target_scope,
            primary_metrics=[task.metric_key],
            guardrail_metrics=[f"{task.metric_key}_guardrail"],
            risks=["Synthetic evidence may not generalize."],
            stop_conditions=["Stop if the primary metric worsens."],
            rollback_conditions=["Rollback the synthetic candidate intervention."],
        ),
        requires_human_approval=actionable,
    )
