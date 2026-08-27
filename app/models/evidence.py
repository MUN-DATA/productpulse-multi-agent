from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    behavior = "behavior"
    feedback = "feedback"
    change = "change"


class EvidenceKind(str, Enum):
    fact = "fact"
    aggregate = "aggregate"
    user_report = "user_report"
    change_record = "change_record"
    counter_evidence = "counter_evidence"


class EvidenceEnvelope(BaseModel):
    evidence_id: str = Field(min_length=1)
    source_type: SourceType
    source_record_ids: List[str] = Field(min_length=1)
    observed_start: datetime
    observed_end: datetime
    collected_at: datetime
    scope: Dict[str, Any]
    summary: str = Field(min_length=1)
    evidence_kind: EvidenceKind
    provenance: Dict[str, Any]
    limitations: List[str]
