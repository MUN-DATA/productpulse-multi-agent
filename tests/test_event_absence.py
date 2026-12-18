from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.analytics.structured_review import AbsenceClaim
from app.config import Settings
from app.repositories import event_absence as repository_module
from app.repositories.base import InvestigationNotFoundError
from app.repositories.event_absence import EventAbsenceRepository, EventCountReceipt
from app.tools.event_absence import EventAbsenceTool


def claim():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return AbsenceClaim(
        subject="test",
        event="refund",
        scope={"platform": "ios"},
        start=start,
        end=start + timedelta(days=1),
    )


def receipt(c, count=0):
    return EventCountReceipt(
        investigation_id=c.subject,
        snapshot="synthetic-v1",
        query_id="query-1",
        event=c.event,
        scope=c.scope,
        start=c.start,
        end=c.end,
        queried_at=c.end,
        count=count,
        witness_event_id="event-1" if count else None,
    )


@pytest.mark.parametrize("count,label", [(0, "insufficient"), (1, "refuted")])
def test_realistic_receipt_keeps_unknown_completeness(count, label):
    c = claim()
    r = receipt(c, count)
    tool = EventAbsenceTool(SimpleNamespace(count=lambda *_: r))
    result = tool.review(c.subject, c)
    assert result.decision.label == label
    assert result.decision.requires_source_review
    assert not result.decision.changes_approval
    assert result.evidence.provenance["data_snapshot_version"] == r.snapshot
    if count:
        assert "event-1" in result.evidence.source_record_ids
    assert "unknown" in result.evidence.limitations[0]
    assert result.evidence.provenance["external_source_authenticated"] is None
    assert result.evidence.provenance["source_authoritative"] is None
    assert result.evidence.provenance["attestation_scope"] == "stored_database_records_only"


@pytest.mark.parametrize(
    "changes",
    [
        {"scope": {"platform": "web"}},
        {"event": "other"},
        {"investigation_id": "other"},
        {"count": 1},
        {"witness_event_id": "made-up"},
    ],
)
def test_mismatched_receipt_rejected(changes):
    c = claim()
    r = receipt(c).model_copy(update=changes)
    with pytest.raises(ValueError):
        EventAbsenceTool(SimpleNamespace(count=lambda *_: r)).review(c.subject, c)


def install_connection(monkeypatch, row):
    calls = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def execute(self, sql, params):
            calls.append((sql, params.copy()))

        def fetchone(self):
            return row

    @contextmanager
    def connection(_):
        yield SimpleNamespace(cursor=lambda **_: Cursor())

    monkeypatch.setattr(repository_module, "runtime_connection", connection)
    return calls


def repo():
    return EventAbsenceRepository(Settings(database_url="postgresql://localhost/productpulse_dev"))


def test_parameterized_single_snapshot_query(monkeypatch):
    c = claim()
    c.event = "refund'; DROP TABLE runtime.product_events; --"
    row = {
        "data_snapshot_version": "snapshot-from-db",
        "observation_start": c.start,
        "observation_end": c.end,
        "count": 1,
        "witness_event_id": "actual-event",
        "queried_at": c.end,
    }
    calls = install_connection(monkeypatch, row)
    result = repo().count(c.subject, c)
    assert len(calls) == 1
    sql, params = calls[0]
    assert c.event not in sql and params["event"] == c.event
    assert "occurred_at < %(end)s" in sql
    assert "data_snapshot_version = i.data_snapshot_version" in sql
    assert result.snapshot == "snapshot-from-db"
    assert result.witness_event_id == "actual-event"


@pytest.mark.parametrize("kind", ["subject", "scope", "empty_window"])
def test_invalid_requests_never_query(monkeypatch, kind):
    calls = install_connection(monkeypatch, None)
    c = claim()
    if kind == "subject":
        c.subject = "other"
    elif kind == "scope":
        c.scope = {"unsupported": "value"}
    else:
        c.end = c.start
    with pytest.raises(ValueError):
        repo().count("test", c)
    assert calls == []


def test_missing_investigation_not_zero_events(monkeypatch):
    install_connection(monkeypatch, None)
    with pytest.raises(InvestigationNotFoundError):
        repo().count("test", claim())


def test_outside_window_not_zero_events(monkeypatch):
    c = claim()
    install_connection(monkeypatch, {"observation_start": c.end, "observation_end": c.end})
    with pytest.raises(ValueError, match="outside"):
        repo().count("test", c)
