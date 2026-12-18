from fastapi.testclient import TestClient

from app.main import app


def test_api_reads_real_postgres_without_promoting_empty_result():
    payload = dict(
        kind="absence",
        subject="investigation:pp-g-001",
        event="__productpulse_nonexistent_event_probe__",
        scope={"platform": "android"},
        start="2026-06-10T00:00:00Z",
        end="2026-06-17T00:00:00Z",
    )
    with TestClient(app) as client:
        result = client.post(
            "/v1/investigations/investigation:pp-g-001/reviews/event-absence", json=payload
        )
        assert result.status_code == 200, result.text
        data = result.json()
        assert data["receipt"]["count"] == 0
        assert data["decision"]["label"] == "insufficient"
        assert data["decision"]["requires_source_review"]
        assert not data["decision"]["changes_approval"]
        assert data["evidence"]["provenance"]["external_source_authenticated"] is None
        assert client.get("/health").status_code == 200
        payload["end"] = "2026-06-18T00:00:00Z"
        assert (
            client.post(
                "/v1/investigations/investigation:pp-g-001/reviews/event-absence", json=payload
            ).status_code
            == 422
        )
