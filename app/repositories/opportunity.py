from __future__ import annotations

from typing import Any, Dict, List

from psycopg.rows import dict_row

from app.config import Settings
from app.db import runtime_connection
from app.repositories.base import get_investigation


class OpportunityRepository:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def list_for_investigation(self, investigation_id: str) -> List[Dict[str, Any]]:
        with runtime_connection(self._settings) as connection:
            investigation = get_investigation(connection, investigation_id)
            if investigation["task_kind"] != "opportunity_discovery":
                raise ValueError("opportunity candidates require an opportunity_discovery task")
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT *
                    FROM runtime.opportunity_candidates
                    WHERE investigation_id = %s
                      AND data_snapshot_version = %s
                    ORDER BY candidate_id
                    """,
                    (investigation_id, investigation["data_snapshot_version"]),
                )
                rows = [dict(row) for row in cursor.fetchall()]
        if not rows:
            raise LookupError(f"No opportunity candidates found for {investigation_id}")
        return rows
