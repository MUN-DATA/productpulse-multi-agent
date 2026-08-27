from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class RequestedAction(str, Enum):
    diagnose_only = "diagnose_only"
    draft_issue = "draft_issue"
    draft_experiment = "draft_experiment"


class InvestigationTask(BaseModel):
    investigation_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    metric_key: str = Field(min_length=1)
    observation_start: datetime
    observation_end: datetime
    comparison_start: datetime
    comparison_end: datetime
    requested_scope: Dict[str, Any]
    release_hint: Optional[str] = None
    requested_action: RequestedAction
    data_snapshot_version: str = Field(min_length=1)
