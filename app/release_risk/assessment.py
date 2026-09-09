from __future__ import annotations

from enum import Enum

from pydantic import Field, model_validator

from app.models.diagnosis import StrictModel
from app.models.investigation import InvestigationTask, RequestedAction, TaskKind
from app.multi_agent.approval_policy import decide_approval

RELEASE_RISK_POLICY_VERSION = "release-risk-policy-v0.1"


class ReleaseReadiness(str, Enum):
    ready_for_approval = "ready_for_approval"
    blocked = "blocked"


class ReleaseRiskInput(StrictModel):
    release_candidate_id: str = Field(min_length=1)
    target_metrics: list[str]
    guardrail_metrics: list[str]
    monitoring_signals: list[str]
    rollback_conditions: list[str]
    rollout_percentage: int = Field(ge=1, le=100)
    rollback_available: bool
    unresolved_blocking_risks: list[str]
    behavior_evidence_ids: list[str]
    feedback_evidence_ids: list[str]
    change_evidence_ids: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_evidence_prefixes(self) -> "ReleaseRiskInput":
        for prefix, ids in {
            "behavior": self.behavior_evidence_ids,
            "feedback": self.feedback_evidence_ids,
            "change": self.change_evidence_ids,
        }.items():
            if any(not item.startswith(f"{prefix}:") for item in ids):
                raise ValueError(f"{prefix} evidence ID has the wrong source prefix")
        return self


class ReleaseCheck(StrictModel):
    check_id: str
    passed: bool
    explanation: str


class ReleaseRiskAssessment(StrictModel):
    investigation_id: str
    release_candidate_id: str
    readiness: ReleaseReadiness
    checks: list[ReleaseCheck]
    blocking_reasons: list[str]
    evidence_ids: list[str]
    requires_human_approval: bool
    approval_reason_code: str
    policy_version: str = RELEASE_RISK_POLICY_VERSION


class ReleaseRiskAssessmentRequest(StrictModel):
    task: InvestigationTask
    release: ReleaseRiskInput


def assess_release_risk(
    task: InvestigationTask,
    release: ReleaseRiskInput,
) -> ReleaseRiskAssessment:
    if task.task_kind != TaskKind.pre_release_risk_review:
        raise ValueError("release assessment requires a pre_release_risk_review task")
    if task.requested_action != RequestedAction.draft_release_checklist:
        raise ValueError("release assessment requires draft_release_checklist")

    checks = [
        _check("target_metrics", bool(release.target_metrics), "Target metrics are configured."),
        _check("guardrails", bool(release.guardrail_metrics), "Guardrail metrics are configured."),
        _check(
            "monitoring",
            bool(release.monitoring_signals),
            "Monitoring signals are configured.",
        ),
        _check(
            "rollback",
            release.rollback_available and bool(release.rollback_conditions),
            "Rollback is available and has explicit trigger conditions.",
        ),
        _check(
            "staged_rollout",
            release.rollout_percentage < 100,
            "The initial rollout is below 100 percent.",
        ),
        _check(
            "blocking_risks",
            not release.unresolved_blocking_risks,
            "No known blocking risk remains unresolved.",
        ),
    ]
    blocking = [check.check_id for check in checks if not check.passed]
    blocking.extend(release.unresolved_blocking_risks)
    ready = not blocking
    approval = decide_approval(task.requested_action, action_ready=ready)
    return ReleaseRiskAssessment(
        investigation_id=task.investigation_id,
        release_candidate_id=release.release_candidate_id,
        readiness=(ReleaseReadiness.ready_for_approval if ready else ReleaseReadiness.blocked),
        checks=checks,
        blocking_reasons=blocking,
        evidence_ids=list(
            dict.fromkeys(
                release.behavior_evidence_ids
                + release.feedback_evidence_ids
                + release.change_evidence_ids
            )
        ),
        requires_human_approval=approval.requires_human_approval,
        approval_reason_code=approval.reason_code,
    )


def _check(check_id: str, passed: bool, success_text: str) -> ReleaseCheck:
    return ReleaseCheck(
        check_id=check_id,
        passed=passed,
        explanation=success_text if passed else f"Required release check failed: {check_id}.",
    )
