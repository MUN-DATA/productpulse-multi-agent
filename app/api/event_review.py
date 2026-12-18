"""Explicit read-only review endpoint; no model fallback or approval changes."""

from fastapi import APIRouter, Depends, HTTPException
from psycopg import OperationalError
from psycopg.errors import QueryCanceled

from app.analytics.structured_review import AbsenceClaim
from app.config import Settings
from app.repositories.base import InvestigationNotFoundError
from app.repositories.event_absence import EventAbsenceRepository
from app.tools.event_absence import EventAbsenceReview, EventAbsenceTool

router = APIRouter()


def event_review_tool() -> EventAbsenceTool:
    return EventAbsenceTool(EventAbsenceRepository(Settings.from_env()))


@router.post(
    "/v1/investigations/{investigation_id}/reviews/event-absence",
    response_model=EventAbsenceReview,
    description=(
        "Optional review of explicitly scoped event absence. Stored records only; "
        "zero records do not establish real-world absence. No model or writes."
    ),
)
def review_event_absence(
    investigation_id: str,
    claim: AbsenceClaim,
    tool: EventAbsenceTool = Depends(event_review_tool),
) -> EventAbsenceReview:
    if claim.subject != investigation_id:
        raise HTTPException(status_code=422, detail="Claim subject must match investigation")
    try:
        return tool.review(investigation_id, claim)
    except InvestigationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Investigation not found") from exc
    except QueryCanceled as exc:
        raise HTTPException(status_code=504, detail="Event query timed out") from exc
    except OperationalError as exc:
        raise HTTPException(status_code=503, detail="Event database unavailable") from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail="Invalid event review request or receipt"
        ) from exc
