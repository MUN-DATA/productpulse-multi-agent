from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from psycopg import OperationalError
from psycopg.errors import QueryCanceled

from app.api.event_review import event_review_tool
from app.main import app
from app.repositories.base import InvestigationNotFoundError

PATH = "/v1/investigations/investigation:pp-g-001/reviews/event-absence"
PAYLOAD = dict(
    kind="absence",
    subject="investigation:pp-g-001",
    event="refund",
    scope={"platform": "android"},
    start="2026-06-10T00:00:00Z",
    end="2026-06-17T00:00:00Z",
)


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "extra",
    [dict(authenticated=True), dict(kind="state"), dict(subject="other"), dict(start="bad-date")],
)
def test_invalid_input_never_reaches_query(client, extra):
    def forbidden(*_):
        raise AssertionError("must not query")

    app.dependency_overrides[event_review_tool] = lambda: SimpleNamespace(review=forbidden)
    assert client.post(PATH, json={**PAYLOAD, **extra}).status_code == 422


@pytest.mark.parametrize(
    "error,status",
    [
        (OperationalError, 503),
        (QueryCanceled, 504),
        (InvestigationNotFoundError, 404),
        (ValueError, 422),
    ],
)
def test_errors_are_bounded_and_do_not_disclose_connection_details(client, error, status):
    calls = []

    def failed(*_):
        calls.append(1)
        raise error("secret_connection_string")

    app.dependency_overrides[event_review_tool] = lambda: SimpleNamespace(review=failed)
    response = client.post(PATH, json=PAYLOAD)
    assert response.status_code == status
    assert "secret_connection_string" not in response.text
    assert calls == [1]
