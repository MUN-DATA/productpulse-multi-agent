import pytest
from fastapi.testclient import TestClient

from app.api.live_demo import app

client = TestClient(app)
URL = "/runs/00000000-0000-0000-0000-000000000000"


def test_requires_demo_header():
    assert client.post("/runs").status_code == 403
    assert client.post(URL).status_code == 403


@pytest.mark.parametrize(
    "body",
    [
        {"approved": "false", "reason": "test"},
        {"approved": True, "reason": "  "},
        {"approved": True, "reason": "test", "report": {}},
    ],
)
def test_invalid_decision_never_reaches_workflow(body):
    assert client.post(URL, headers={"X-ProductPulse": "demo"}, json=body).status_code == 422
