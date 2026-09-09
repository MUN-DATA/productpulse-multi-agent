from __future__ import annotations

from typing import Any, Dict

from psycopg import Connection
from psycopg.rows import dict_row


class InvestigationNotFoundError(LookupError):
    pass


def get_investigation(connection: Connection, investigation_id: str) -> Dict[str, Any]:
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT
                task_kind,
                investigation_id,
                query,
                metric_key,
                observation_start,
                observation_end,
                comparison_start,
                comparison_end,
                requested_scope,
                release_hint,
                requested_action,
                data_snapshot_version
            FROM runtime.investigations
            WHERE investigation_id = %s
            """,
            (investigation_id,),
        )
        row = cursor.fetchone()
    if row is None:
        raise InvestigationNotFoundError(investigation_id)
    return dict(row)
