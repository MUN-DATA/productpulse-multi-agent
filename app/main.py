from __future__ import annotations

from typing import List

from fastapi import FastAPI, HTTPException

from app.config import Settings
from app.models.evidence import EvidenceEnvelope
from app.repositories.base import InvestigationNotFoundError
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

app = FastAPI(title="ProductPulse", version="0.1.0")


def _settings() -> Settings:
    return Settings.from_env()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "phase": "1"}


def _not_found(error: InvestigationNotFoundError) -> HTTPException:
    return HTTPException(status_code=404, detail=f"Investigation not found: {error}")


@app.get(
    "/v1/investigations/{investigation_id}/evidence/behavior",
    response_model=List[EvidenceEnvelope],
)
def behavior_evidence(investigation_id: str) -> List[EvidenceEnvelope]:
    try:
        return BehaviorTool(BehaviorRepository(_settings())).investigate(investigation_id)
    except InvestigationNotFoundError as error:
        raise _not_found(error) from error


@app.get(
    "/v1/investigations/{investigation_id}/evidence/feedback",
    response_model=List[EvidenceEnvelope],
)
def feedback_evidence(investigation_id: str) -> List[EvidenceEnvelope]:
    try:
        return FeedbackTool(FeedbackRepository(_settings())).investigate(investigation_id)
    except InvestigationNotFoundError as error:
        raise _not_found(error) from error


@app.get(
    "/v1/investigations/{investigation_id}/evidence/change",
    response_model=List[EvidenceEnvelope],
)
def change_evidence(investigation_id: str) -> List[EvidenceEnvelope]:
    try:
        return ChangeTool(ChangeRepository(_settings())).investigate(investigation_id)
    except InvestigationNotFoundError as error:
        raise _not_found(error) from error
