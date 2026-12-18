from __future__ import annotations

from dataclasses import dataclass

from app.models.investigation import RequestedAction

APPROVAL_POLICY_VERSION = "deterministic-approval-v0.2"


@dataclass(frozen=True)
class ApprovalPolicyDecision:
    requires_human_approval: bool
    reason_code: str
    policy_version: str = APPROVAL_POLICY_VERSION


def decide_approval(
    requested_action: RequestedAction,
    *,
    action_ready: bool,
    has_blocking_gap: bool = False,
    draft_complete: bool = False,
) -> ApprovalPolicyDecision:
    """Keep approval authority in deterministic code, never in model output.

    A Mock Issue is itself a reviewable record of a problem and may preserve open
    evidence gaps. A Mock Experiment is executable enough to require approval only
    after blocking evidence gaps are resolved and a draft is available.
    """

    if requested_action == RequestedAction.diagnose_only:
        return ApprovalPolicyDecision(False, "read_only_diagnosis")
    if requested_action == RequestedAction.draft_issue:
        return ApprovalPolicyDecision(True, "mock_issue_requires_owner_approval")
    if requested_action == RequestedAction.draft_opportunity:
        if not action_ready:
            return ApprovalPolicyDecision(False, "opportunity_below_validation_gate")
        return ApprovalPolicyDecision(True, "mock_opportunity_requires_owner_approval")
    if requested_action == RequestedAction.draft_release_checklist:
        if not action_ready:
            return ApprovalPolicyDecision(False, "release_checklist_incomplete")
        return ApprovalPolicyDecision(True, "mock_release_checklist_requires_owner_approval")
    if has_blocking_gap:
        return ApprovalPolicyDecision(False, "blocking_evidence_gap")
    if not draft_complete:
        return ApprovalPolicyDecision(False, "experiment_draft_incomplete")
    return ApprovalPolicyDecision(True, "mock_experiment_requires_owner_approval")


def experiment_draft_is_complete(
    *,
    target_scope: list[object],
    primary_metrics: list[str],
    guardrail_metrics: list[str],
    risks: list[str],
    stop_conditions: list[str],
    rollback_conditions: list[str],
) -> bool:
    """Check reviewable experiment structure without trusting model readiness."""

    return all(
        (
            target_scope,
            primary_metrics,
            guardrail_metrics,
            risks,
            stop_conditions,
            rollback_conditions,
        )
    )
