"""Read-only integration checks against the existing ProductPulse PP-G-001 seed."""

from datetime import timedelta

import pytest
from psycopg.rows import dict_row

from app.analytics.structured_review import AbsenceClaim
from app.config import Settings
from app.db import runtime_connection
from app.repositories.base import get_investigation
from app.repositories.event_absence import EventAbsenceRepository
from app.tools.event_absence import EventAbsenceTool


def test_stored_witness_and_empty_query_have_different_meanings():
    settings = Settings.from_env()
    investigation_id = "investigation:pp-g-001"
    with runtime_connection(settings) as connection:
        investigation = get_investigation(connection, investigation_id)
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """SELECT event_id, event_name, platform FROM runtime.product_events
                   WHERE data_snapshot_version = %s AND occurred_at >= %s
                     AND occurred_at < %s ORDER BY event_id LIMIT 1""",
                (
                    investigation["data_snapshot_version"],
                    investigation["observation_start"],
                    investigation["observation_end"],
                ),
            )
            witness = cursor.fetchone()
    assert witness is not None, "PP-G-001 event seed required"
    claim = AbsenceClaim(
        subject=investigation_id,
        event=witness["event_name"],
        scope={"platform": witness["platform"]},
        start=investigation["observation_start"],
        end=investigation["observation_end"],
    )
    tool = EventAbsenceTool(EventAbsenceRepository(settings))
    result = tool.review(investigation_id, claim)
    assert result.decision.label == "refuted"
    assert result.receipt.count > 0
    assert result.receipt.witness_event_id == witness["event_id"]
    claim.event = "__productpulse_nonexistent_event_probe__"
    empty = tool.review(investigation_id, claim)
    assert empty.receipt.count == 0
    assert empty.decision.label == "insufficient"
    claim.end += timedelta(seconds=1)
    with pytest.raises(ValueError, match="outside"):
        tool.review(investigation_id, claim)
