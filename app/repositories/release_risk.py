from __future__ import annotations

from typing import Any, Dict

from psycopg.rows import dict_row

from app.config import Settings
from app.db import runtime_connection
from app.repositories.base import get_investigation


class ReleaseRiskRepository:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get(self, investigation_id: str) -> Dict[str, Any]:
        with runtime_connection(self._settings) as connection:
            task = get_investigation(connection, investigation_id)
            if task["task_kind"] != "pre_release_risk_review":
                raise ValueError("release input requires a pre_release_risk_review task")
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT * FROM runtime.release_risk_inputs
                    WHERE investigation_id = %s AND data_snapshot_version = %s
                    """,
                    (investigation_id, task["data_snapshot_version"]),
                )
                row = cursor.fetchone()
        if row is None:
            raise LookupError(f"No release risk input found for {investigation_id}")
        return dict(row)
