import hashlib
from contextlib import contextmanager
from datetime import datetime, timezone

import pytest

from app.config import Settings
from app.repositories import source_binding as module
from app.repositories.source_binding import SourceBindingRepository


def install(monkeypatch, row):
    calls = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def execute(self, query, parameters):
            calls.append((query.as_string(), parameters))

        def fetchone(self):
            return row

    @contextmanager
    def connection(_):
        from types import SimpleNamespace

        yield SimpleNamespace(cursor=lambda **_: Cursor())

    monkeypatch.setattr(module, "runtime_connection", connection)
    return calls


def settings(**kwargs):
    return Settings(database_url="postgresql://localhost/productpulse_dev", **kwargs)


def test_hash_is_computed_from_actual_row_and_no_payload_is_returned(monkeypatch):
    payload = '{"summary": "synthetic source text"}'
    calls = install(
        monkeypatch,
        dict(
            payload=payload,
            snapshot="s1",
            observed_at=datetime(2026, 11, 24, tzinfo=timezone.utc),
            database_role="productpulse_runtime_reader",
            read_only="on",
        ),
    )
    result = SourceBindingRepository(settings()).check_receipt(
        "inv", "productpulse:runtime:change_records", "id'; DROP TABLE x;--", None
    )
    assert result.observation.binding.payload_sha256 == hashlib.sha256(payload.encode()).hexdigest()
    assert "synthetic source text" not in result.model_dump_json()
    assert result.preflight.reasons == ["missing_receipt"]
    assert result.observation.source_authoritative is None
    query, params = calls[0]
    assert params[1] not in query
    assert '"change_records"' in query and '"change_id"' in query


def test_unknown_source_is_rejected_before_query(monkeypatch):
    calls = install(monkeypatch, None)
    with pytest.raises(ValueError, match="unsupported"):
        SourceBindingRepository(settings()).observe("inv", "evaluation.golden_cases", "id")
    assert calls == []


def test_missing_or_wrong_snapshot_record_is_not_a_success(monkeypatch):
    install(monkeypatch, None)
    with pytest.raises(LookupError):
        SourceBindingRepository(settings()).observe(
            "inv", "productpulse:runtime:change_records", "id"
        )


def test_evaluator_role_cannot_supply_expected_binding():
    with pytest.raises(ValueError, match="reader role"):
        SourceBindingRepository(settings(runtime_role="productpulse_evaluator"))


@pytest.mark.parametrize(
    "role,readonly", [("productpulse_evaluator", "on"), ("productpulse_runtime_reader", "off")]
)
def test_connection_boundary_rechecked(monkeypatch, role, readonly):
    install(monkeypatch, dict(database_role=role, read_only=readonly))
    with pytest.raises(ValueError, match="trust boundary"):
        SourceBindingRepository(settings()).observe(
            "inv", "productpulse:runtime:change_records", "id"
        )
