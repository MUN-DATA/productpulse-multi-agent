from __future__ import annotations

from typing import List

from fastapi import FastAPI, HTTPException

from app.api.event_review import router as event_review_router
from app.config import Settings
from app.db import runtime_connection
from app.models.evidence import EvidenceEnvelope
from app.opportunity.scoring import (
    OpportunityAssessment,
    OpportunityAssessmentRequest,
    OpportunityCandidateInput,
    build_opportunity_assessment,
)
from app.opportunity.signals import OpportunitySignalBuilder
from app.release_risk.assessment import (
    ReleaseRiskAssessment,
    ReleaseRiskAssessmentRequest,
    ReleaseRiskInput,
    assess_release_risk,
)
from app.release_risk.signals import ReleaseRiskSignalBuilder
from app.repositories.base import InvestigationNotFoundError
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

app = FastAPI(title="ProductPulse", version="0.1.0")
app.include_router(event_review_router)


def _settings() -> Settings:
    return Settings.from_env()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": app.version}


@app.get("/ready")
def ready() -> dict:
    with runtime_connection(_settings()) as connection:
        connection.execute("SELECT 1").fetchone()
    return {"status": "ready", "database": "productpulse_dev"}


@app.post(
    "/v1/opportunities/score",
    response_model=OpportunityAssessment,
)
def score_opportunities(
    request: OpportunityAssessmentRequest,
) -> OpportunityAssessment:
    return build_opportunity_assessment(request.task, request.candidates)


@app.get(
    "/v1/opportunities/{investigation_id}/signals",
    response_model=List[OpportunityCandidateInput],
)
def opportunity_signals(investigation_id: str) -> List[OpportunityCandidateInput]:
    try:
        return OpportunitySignalBuilder(_settings()).build(investigation_id)
    except (InvestigationNotFoundError, LookupError) as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/v1/releases/assess", response_model=ReleaseRiskAssessment)
def release_risk_assessment(request: ReleaseRiskAssessmentRequest) -> ReleaseRiskAssessment:
    return assess_release_risk(request.task, request.release)


@app.get(
    "/v1/releases/{investigation_id}/signals",
    response_model=ReleaseRiskInput,
)
def release_risk_signals(investigation_id: str) -> ReleaseRiskInput:
    try:
        return ReleaseRiskSignalBuilder(_settings()).build(investigation_id)
    except (InvestigationNotFoundError, LookupError) as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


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
