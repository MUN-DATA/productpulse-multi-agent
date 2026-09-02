from __future__ import annotations

from enum import Enum
from typing import List

from pydantic import BaseModel, ConfigDict, Field


class ConfidenceLevel(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScopeDimension(StrictModel):
    name: str = Field(min_length=1)
    values: List[str] = Field(min_length=1)


class RootCauseHypothesis(StrictModel):
    hypothesis_id: str = Field(min_length=1)
    statement: str = Field(min_length=1)
    confidence: ConfidenceLevel
    supporting_evidence_ids: List[str]
    contradicting_evidence_ids: List[str]
    information_gaps: List[str]


class ValidationPlan(StrictModel):
    recommended_action: str = Field(min_length=1)
    target_scope: List[ScopeDimension]
    primary_metrics: List[str]
    guardrail_metrics: List[str]
    risks: List[str]
    stop_conditions: List[str]
    rollback_conditions: List[str]


class DiagnosisReport(StrictModel):
    investigation_id: str = Field(min_length=1)
    anomaly_summary: str = Field(min_length=1)
    affected_scope: List[ScopeDimension]
    hypotheses: List[RootCauseHypothesis] = Field(min_length=1, max_length=3)
    known_facts: List[str]
    unknowns: List[str]
    validation_plan: ValidationPlan
    requires_human_approval: bool
