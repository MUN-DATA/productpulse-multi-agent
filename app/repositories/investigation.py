from __future__ import annotations

from app.config import Settings
from app.db import runtime_connection
from app.models.investigation import InvestigationTask
from app.repositories.base import get_investigation


class InvestigationRepository:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get(self, investigation_id: str) -> InvestigationTask:
        with runtime_connection(self._settings) as connection:
            row = get_investigation(connection, investigation_id)
        return InvestigationTask.model_validate(row)
