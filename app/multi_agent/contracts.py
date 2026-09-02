from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Dict, List, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from app.models.evidence import EvidenceEnvelope, SourceType


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BranchStatus(str, Enum):
    completed = "completed"
    failed = "failed"


class GraphStatus(str, Enum):
    completed = "completed"
    partial = "partial"
    failed = "failed"


class RoutingDecision(StrictModel):
    sources: List[SourceType] = Field(min_length=1, max_length=3)
    reasons: Dict[SourceType, str]


class SpecialistContext(StrictModel):
    investigation_id: str
    data_snapshot_version: str
    context_fields: Dict[str, Any]


class SpecialistFinding(StrictModel):
    facts: List[str]
    counter_signals: List[str]
    limitations: List[str]
    evidence_ids: List[str]


class SpecialistResult(StrictModel):
    agent_name: str
    source_type: SourceType
    status: BranchStatus
    context_fields: List[str]
    evidence: List[EvidenceEnvelope] = Field(default_factory=list)
    finding: SpecialistFinding | None = None
    error_type: str | None = None
    error_message: str | None = None


def merge_branch_results(
    current: Dict[str, Dict[str, Any]],
    update: Dict[str, Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    """Merge parallel results idempotently, replacing an older result per source."""

    return {**current, **update}


class InvestigationGraphState(TypedDict, total=False):
    investigation_id: str
    task: Dict[str, Any]
    routed_sources: List[str]
    routing_reasons: Dict[str, str]
    branch_results: Annotated[Dict[str, Dict[str, Any]], merge_branch_results]
    evidence: List[Dict[str, Any]]
    failures: List[Dict[str, Any]]
    status: str
