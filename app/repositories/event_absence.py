"""Read-only scoped event counts. No collection completeness is inferred from SQL."""

import hashlib
import json
from datetime import datetime

from psycopg.rows import dict_row
from pydantic import Field, StrictInt

from app.analytics.structured_review import AbsenceClaim
from app.config import Settings
from app.db import runtime_connection
from app.models.diagnosis import StrictModel
from app.repositories.base import InvestigationNotFoundError

SUPPORTED_SCOPE = frozenset({"platform", "app_version", "region", "os_version", "user_group"})


class EventCountReceipt(StrictModel):
    investigation_id: str
    snapshot: str
    query_id: str
    event: str
    scope: dict[str, str]
    start: datetime
    end: datetime
    queried_at: datetime
    count: StrictInt = Field(ge=0)
    witness_event_id: str | None


class EventAbsenceRepository:
    def __init__(self, settings: Settings):
        self.settings = settings

    def count(self, investigation_id: str, claim: AbsenceClaim) -> EventCountReceipt:
        if claim.subject != investigation_id:
            raise ValueError("claim subject must identify the investigation")
        if not set(claim.scope) <= SUPPORTED_SCOPE or not all(
            v.strip() for v in claim.scope.values()
        ):
            raise ValueError("unsupported or empty scope filter")
        if claim.start >= claim.end:
            raise ValueError("nonempty half-open event window required")
        parameters = {
            "investigation_id": investigation_id,
            "event": claim.event,
            "start": claim.start,
            "end": claim.end,
            **{k: claim.scope.get(k) for k in SUPPORTED_SCOPE},
        }
        # One statement observes investigation metadata and events at the same
        # PostgreSQL statement snapshot, without changing shared connection setup.
        with runtime_connection(self.settings) as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT i.data_snapshot_version, i.observation_start, i.observation_end,
                           e.count, e.witness_event_id, statement_timestamp() AS queried_at
                    FROM runtime.investigations i
                    LEFT JOIN LATERAL (
                        SELECT count(*) AS count, min(event_id) AS witness_event_id
                        FROM runtime.product_events
                        WHERE data_snapshot_version = i.data_snapshot_version
                          AND i.observation_start <= %(start)s
                          AND %(end)s <= i.observation_end
                          AND event_name = %(event)s
                          AND occurred_at >= %(start)s AND occurred_at < %(end)s
                          AND (%(platform)s::text IS NULL OR platform = %(platform)s)
                          AND (%(app_version)s::text IS NULL OR app_version = %(app_version)s)
                          AND (%(region)s::text IS NULL OR region = %(region)s)
                          AND (%(os_version)s::text IS NULL OR os_version = %(os_version)s)
                          AND (%(user_group)s::text IS NULL OR user_group = %(user_group)s)
                    ) e ON true
                    WHERE i.investigation_id = %(investigation_id)s
                    """,
                    parameters,
                )
                row = cursor.fetchone()
        if row is None:
            raise InvestigationNotFoundError(investigation_id)
        if not row["observation_start"] <= claim.start < claim.end <= row["observation_end"]:
            raise ValueError("claim window outside investigation")
        parameters["snapshot"] = row["data_snapshot_version"]
        query = json.dumps(
            {"investigation_id": investigation_id, **parameters}, sort_keys=True, default=str
        )
        query_id = "event-query-" + hashlib.sha256(query.encode()).hexdigest()
        return EventCountReceipt(
            investigation_id=investigation_id,
            snapshot=parameters["snapshot"],
            query_id=query_id,
            event=claim.event,
            scope=claim.scope,
            start=claim.start,
            end=claim.end,
            queried_at=row["queried_at"],
            count=int(row["count"]),
            witness_event_id=row["witness_event_id"],
        )
