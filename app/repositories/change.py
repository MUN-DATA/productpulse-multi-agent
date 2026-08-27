from __future__ import annotations

from typing import Any, Dict, List

from psycopg.rows import dict_row

from app.config import Settings
from app.db import runtime_connection
from app.repositories.base import get_investigation


class ChangeRepository:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def list_for_investigation(self, investigation_id: str) -> List[Dict[str, Any]]:
        with runtime_connection(self._settings) as connection:
            investigation = get_investigation(connection, investigation_id)
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT *
                    FROM runtime.change_records
                    WHERE data_snapshot_version = %s
                      AND effective_at >= %s
                      AND effective_at < %s
                    ORDER BY effective_at, change_id
                    """,
                    (
                        investigation["data_snapshot_version"],
                        investigation["comparison_start"],
                        investigation["observation_end"],
                    ),
                )
                return [dict(row) for row in cursor.fetchall()]
