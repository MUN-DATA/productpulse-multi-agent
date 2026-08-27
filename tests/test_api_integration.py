import os

from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)

from app.main import app  # noqa: E402

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "phase": "1"}


def test_behavior_evidence_endpoint() -> None:
    response = client.get(
        "/v1/investigations/investigation:pp-g-001/evidence/behavior"
    )
    assert response.status_code == 200
    assert len(response.json()) == 3
    assert all(
        item["observed_start"].endswith("Z") or item["observed_start"].endswith("+00:00")
        for item in response.json()
    )


def test_feedback_evidence_endpoint() -> None:
    response = client.get(
        "/v1/investigations/investigation:pp-g-001/evidence/feedback"
    )
    assert response.status_code == 200
    assert {item["evidence_id"] for item in response.json()} == {
        "feedback:theme:001",
        "feedback:distractor:001",
    }


def test_change_evidence_endpoint() -> None:
    response = client.get(
        "/v1/investigations/investigation:pp-g-001/evidence/change"
    )
    assert response.status_code == 200
    assert {item["evidence_id"] for item in response.json()} == {
        "change:flag:001",
        "change:distractor:001",
    }


def test_missing_investigation_returns_404() -> None:
    response = client.get("/v1/investigations/missing/evidence/change")
    assert response.status_code == 404
