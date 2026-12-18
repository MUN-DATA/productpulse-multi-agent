from __future__ import annotations

from enum import Enum
from typing import List, Protocol

from pydantic import Field, model_validator

from app.baseline.contracts import ModelCallResult
from app.evidence_roles import assert_no_counter_evidence_support
from app.models.diagnosis import RootCauseHypothesis, ScopeDimension, StrictModel
from app.models.evidence import EvidenceEnvelope, SourceType
from app.models.investigation import InvestigationTask


class FollowUpRequest(StrictModel):
    source_type: SourceType
    summary: str = Field(min_length=1)
    required_fields: List[str] = Field(min_length=1)
    blocks_requested_action: bool


class ValidationIntent(StrictModel):
    recommended_action: str = Field(min_length=1)
    target_scope: List[ScopeDimension]
    primary_metrics: List[str] = Field(min_length=1)
    guardrail_metrics: List[str] = Field(min_length=1)
    risks: List[str] = Field(min_length=1)
    stop_conditions: List[str] = Field(min_length=1)
    rollback_conditions: List[str] = Field(min_length=1)


class HypothesisRelationship(str, Enum):
    primary_candidate = "primary_candidate"
    contributing_issue = "contributing_issue"
    alternative = "alternative"
    unlikely = "unlikely"


class ScopeAlignment(str, Enum):
    full = "full"
    partial = "partial"
    mismatch = "mismatch"
    unknown = "unknown"


class MetricAlignment(str, Enum):
    direct = "direct"
    indirect = "indirect"
    none = "none"
    unknown = "unknown"


class ReviewHypothesis(RootCauseHypothesis):
    supporting_evidence_ids: List[str] = Field(min_length=1)
    relationship_to_primary_anomaly: HypothesisRelationship
    scope_alignment: ScopeAlignment
    metric_alignment: MetricAlignment
    rank_rationale: str = Field(min_length=1)


class ReviewDraft(StrictModel):
    anomaly_summary: str = Field(min_length=1)
    affected_scope: List[ScopeDimension]
    hypotheses: List[ReviewHypothesis] = Field(min_length=1, max_length=3)
    known_facts: List[str]
    unknowns: List[str]
    validation_intent: ValidationIntent
    follow_up_requests: List[FollowUpRequest] = Field(max_length=1)
    action_ready: bool

    @model_validator(mode="after")
    def enforce_hypothesis_obligations(self) -> "ReviewDraft":
        for hypothesis in self.hypotheses:
            if hypothesis.confidence.value in {"medium", "high"}:
                if not hypothesis.supporting_evidence_ids:
                    raise ValueError("medium/high hypothesis requires supporting evidence")
                if not hypothesis.contradicting_evidence_ids and not hypothesis.information_gaps:
                    raise ValueError("medium/high hypothesis must record counter-evidence or a gap")
            if (
                hypothesis.relationship_to_primary_anomaly
                == HypothesisRelationship.primary_candidate
                and hypothesis.metric_alignment == MetricAlignment.none
            ):
                raise ValueError("primary candidate cannot have no metric alignment")
            if (
                hypothesis.relationship_to_primary_anomaly
                == HypothesisRelationship.primary_candidate
                and hypothesis.scope_alignment == ScopeAlignment.mismatch
            ):
                raise ValueError("primary candidate cannot have mismatched scope")
        primary_count = sum(
            item.relationship_to_primary_anomaly
            == HypothesisRelationship.primary_candidate
            for item in self.hypotheses
        )
        if self.action_ready and primary_count != 1:
            raise ValueError("action-ready review requires exactly one primary candidate")
        return self


class ReviewerModel(Protocol):
    @property
    def model_name(self) -> str: ...

    def review(
        self,
        task: InvestigationTask,
        evidence: List[EvidenceEnvelope],
        review_round: int,
    ) -> ModelCallResult[ReviewDraft]: ...


class EvidenceReviewer:
    _forbidden_causal_phrases = (
        "proved that",
        "proves that",
        "definitely caused",
        "已证明导致",
        "确定导致",
    )

    def __init__(self, model: ReviewerModel) -> None:
        self._model = model

    def review(
        self,
        task: InvestigationTask,
        evidence: List[EvidenceEnvelope],
        *,
        review_round: int = 1,
    ) -> ModelCallResult[ReviewDraft]:
        if review_round not in {1, 2}:
            raise ValueError("Reviewer round must be 1 or 2")
        result = self._model.review(task, evidence, review_round)
        draft = result.value
        available = {item.evidence_id for item in evidence}
        for hypothesis in draft.hypotheses:
            citations = {
                *hypothesis.supporting_evidence_ids,
                *hypothesis.contradicting_evidence_ids,
            }
            unknown = citations - available
            if unknown:
                raise ValueError(f"Reviewer cited unavailable evidence: {sorted(unknown)}")
            normalized = hypothesis.statement.lower()
            if any(phrase in normalized for phrase in self._forbidden_causal_phrases):
                raise ValueError("Reviewer used unsupported causal language")
        assert_no_counter_evidence_support(draft.hypotheses, evidence)
        return result
