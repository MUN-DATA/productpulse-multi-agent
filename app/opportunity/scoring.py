from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

from pydantic import Field, model_validator

from app.models.diagnosis import StrictModel
from app.models.investigation import InvestigationTask, RequestedAction, TaskKind
from app.multi_agent.approval_policy import decide_approval

OPPORTUNITY_SCORING_VERSION = "opportunity-scoring-v0.1"


class OpportunityDisposition(str, Enum):
    validate = "validate"
    monitor = "monitor"
    deprioritize = "deprioritize"


class OpportunityCandidateInput(StrictModel):
    candidate_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    problem_statement: str = Field(min_length=1)
    total_feedback_items: int = Field(ge=0)
    unique_requesters: int = Field(ge=0)
    affected_sessions: int = Field(ge=0)
    eligible_sessions: int = Field(gt=0)
    behavior_delta_relative: Decimal | None = None
    feedback_evidence_ids: list[str]
    behavior_evidence_ids: list[str]
    change_evidence_ids: list[str]
    evidence_gaps: list[str]

    @model_validator(mode="after")
    def validate_signal_consistency(self) -> "OpportunityCandidateInput":
        if self.unique_requesters > self.total_feedback_items:
            raise ValueError("unique requesters cannot exceed feedback items")
        if self.affected_sessions > self.eligible_sessions:
            raise ValueError("affected sessions cannot exceed eligible sessions")
        if self.total_feedback_items and not self.feedback_evidence_ids:
            raise ValueError("feedback counts require feedback evidence")
        if self.behavior_delta_relative is not None and not self.behavior_evidence_ids:
            raise ValueError("behavior delta requires behavior evidence")
        expected_prefixes = {
            "feedback": self.feedback_evidence_ids,
            "behavior": self.behavior_evidence_ids,
            "change": self.change_evidence_ids,
        }
        for prefix, evidence_ids in expected_prefixes.items():
            if any(not evidence_id.startswith(f"{prefix}:") for evidence_id in evidence_ids):
                raise ValueError(f"{prefix} evidence ID has the wrong source prefix")
        return self


class OpportunityScoreComponents(StrictModel):
    demand: Decimal = Field(ge=0, le=1)
    behavior_friction: Decimal = Field(ge=0, le=1)
    affected_reach: Decimal = Field(ge=0, le=1)
    evidence_coverage: Decimal = Field(ge=0, le=1)


class RankedOpportunity(StrictModel):
    rank: int = Field(gt=0)
    candidate_id: str
    title: str
    problem_statement: str
    score: Decimal = Field(ge=0, le=1)
    score_components: OpportunityScoreComponents
    disposition: OpportunityDisposition
    evidence_ids: list[str]
    evidence_gaps: list[str]
    scoring_version: str = OPPORTUNITY_SCORING_VERSION


class OpportunityAssessment(StrictModel):
    investigation_id: str
    ranked_candidates: list[RankedOpportunity] = Field(min_length=1)
    recommended_candidate_id: str | None
    requires_human_approval: bool
    approval_reason_code: str
    scoring_version: str = OPPORTUNITY_SCORING_VERSION


class OpportunityAssessmentRequest(StrictModel):
    task: InvestigationTask
    candidates: list[OpportunityCandidateInput] = Field(min_length=1)


def build_opportunity_assessment(
    task: InvestigationTask,
    candidates: list[OpportunityCandidateInput],
) -> OpportunityAssessment:
    if task.task_kind != TaskKind.opportunity_discovery:
        raise ValueError("opportunity assessment requires an opportunity_discovery task")
    if task.requested_action != RequestedAction.draft_opportunity:
        raise ValueError("opportunity assessment requires draft_opportunity")
    ranked = rank_opportunities(candidates)
    recommended = next(
        (
            candidate
            for candidate in ranked
            if candidate.disposition == OpportunityDisposition.validate
        ),
        None,
    )
    approval = decide_approval(
        task.requested_action,
        action_ready=recommended is not None,
    )
    return OpportunityAssessment(
        investigation_id=task.investigation_id,
        ranked_candidates=ranked,
        recommended_candidate_id=(recommended.candidate_id if recommended is not None else None),
        requires_human_approval=approval.requires_human_approval,
        approval_reason_code=approval.reason_code,
    )


def rank_opportunities(
    candidates: list[OpportunityCandidateInput],
) -> list[RankedOpportunity]:
    if not candidates:
        raise ValueError("at least one opportunity candidate is required")
    if len({candidate.candidate_id for candidate in candidates}) != len(candidates):
        raise ValueError("opportunity candidate IDs must be unique")

    scored = [(candidate, _components(candidate)) for candidate in candidates]
    scored.sort(
        key=lambda item: (
            -_weighted_score(item[1]),
            -item[0].unique_requesters,
            item[0].candidate_id,
        )
    )
    return [
        _ranked(candidate, components, rank=index)
        for index, (candidate, components) in enumerate(scored, start=1)
    ]


def _components(candidate: OpportunityCandidateInput) -> OpportunityScoreComponents:
    demand = _clamp(Decimal(candidate.unique_requesters) / Decimal(50))
    friction = Decimal("0")
    if candidate.behavior_delta_relative is not None:
        friction = _clamp(max(Decimal("0"), -candidate.behavior_delta_relative) / Decimal("0.25"))
    reach = _clamp(Decimal(candidate.affected_sessions) / Decimal(candidate.eligible_sessions))
    covered_sources = sum(
        bool(ids)
        for ids in (
            candidate.feedback_evidence_ids,
            candidate.behavior_evidence_ids,
            candidate.change_evidence_ids,
        )
    )
    coverage = Decimal(covered_sources) / Decimal(3)
    return OpportunityScoreComponents(
        demand=_quantize(demand),
        behavior_friction=_quantize(friction),
        affected_reach=_quantize(reach),
        evidence_coverage=_quantize(coverage),
    )


def _weighted_score(components: OpportunityScoreComponents) -> Decimal:
    return _quantize(
        components.demand * Decimal("0.30")
        + components.behavior_friction * Decimal("0.35")
        + components.affected_reach * Decimal("0.20")
        + components.evidence_coverage * Decimal("0.15")
    )


def _ranked(
    candidate: OpportunityCandidateInput,
    components: OpportunityScoreComponents,
    *,
    rank: int,
) -> RankedOpportunity:
    score = _weighted_score(components)
    # Feedback alone may create a monitoring lead, but not an experiment-ready claim.
    if score >= Decimal("0.65") and candidate.behavior_evidence_ids:
        disposition = OpportunityDisposition.validate
    elif score >= Decimal("0.40"):
        disposition = OpportunityDisposition.monitor
    else:
        disposition = OpportunityDisposition.deprioritize
    return RankedOpportunity(
        rank=rank,
        candidate_id=candidate.candidate_id,
        title=candidate.title,
        problem_statement=candidate.problem_statement,
        score=score,
        score_components=components,
        disposition=disposition,
        evidence_ids=list(
            dict.fromkeys(
                candidate.feedback_evidence_ids
                + candidate.behavior_evidence_ids
                + candidate.change_evidence_ids
            )
        ),
        evidence_gaps=candidate.evidence_gaps,
    )


def _clamp(value: Decimal) -> Decimal:
    return min(Decimal("1"), max(Decimal("0"), value))


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
