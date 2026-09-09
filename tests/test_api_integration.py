import os

from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev")

from app.main import app  # noqa: E402

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0"}


def test_readiness_checks_the_dedicated_database() -> None:
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "productpulse_dev"}


def test_opportunity_scoring_endpoint_is_deterministic_and_requires_no_model() -> None:
    response = client.post(
        "/v1/opportunities/score",
        json={
            "task": {
                "task_kind": "opportunity_discovery",
                "investigation_id": "opportunity:api-test",
                "query": "Which opportunity should be validated?",
                "metric_key": "task_completion_rate",
                "observation_start": "2026-09-01T00:00:00Z",
                "observation_end": "2026-09-08T00:00:00Z",
                "comparison_start": "2026-08-25T00:00:00Z",
                "comparison_end": "2026-09-01T00:00:00Z",
                "requested_scope": {"platform": ["web"]},
                "requested_action": "draft_opportunity",
                "data_snapshot_version": "synthetic-opportunity-api-test",
            },
            "candidates": [
                {
                    "candidate_id": "bulk-export",
                    "title": "Bulk export workflow",
                    "problem_statement": "Users repeat exports due to missing bulk action.",
                    "total_feedback_items": 40,
                    "unique_requesters": 30,
                    "affected_sessions": 500,
                    "eligible_sessions": 1000,
                    "behavior_delta_relative": "-0.20",
                    "feedback_evidence_ids": ["feedback:bulk-export"],
                    "behavior_evidence_ids": ["behavior:bulk-export"],
                    "change_evidence_ids": ["change:bulk-export"],
                    "evidence_gaps": [],
                }
            ],
        },
    )

    assert response.status_code == 200
    assert response.json()["recommended_candidate_id"] == "bulk-export"
    assert response.json()["requires_human_approval"] is True


def test_opportunity_signal_endpoint_rebuilds_database_backed_candidates() -> None:
    response = client.get(
        "/v1/opportunities/investigation:pp-o-001/signals"
    )

    assert response.status_code == 200
    assert {item["candidate_id"] for item in response.json()} == {
        "opportunity:bulk-export:001",
        "opportunity:dark-mode:001",
    }


def test_release_signal_and_assessment_endpoints_apply_deterministic_gate() -> None:
    signal_response = client.get(
        "/v1/releases/investigation:pp-l-002/signals"
    )
    assert signal_response.status_code == 200

    task = {
        "task_kind": "pre_release_risk_review",
        "investigation_id": "release:api-test",
        "query": "Assess synthetic release controls.",
        "metric_key": "search_success_rate",
        "observation_start": "2026-09-01T00:00:00Z",
        "observation_end": "2026-09-08T00:00:00Z",
        "comparison_start": "2026-08-25T00:00:00Z",
        "comparison_end": "2026-09-01T00:00:00Z",
        "requested_scope": {"platforms": ["web"]},
        "requested_action": "draft_release_checklist",
        "data_snapshot_version": "synthetic-api",
    }
    assessment = client.post(
        "/v1/releases/assess",
        json={"task": task, "release": signal_response.json()},
    )
    assert assessment.status_code == 200
    assert assessment.json()["readiness"] == "blocked"
    assert assessment.json()["requires_human_approval"] is False


def test_behavior_evidence_endpoint() -> None:
    response = client.get("/v1/investigations/investigation:pp-g-001/evidence/behavior")
    assert response.status_code == 200
    assert len(response.json()) == 3
    assert all(
        item["observed_start"].endswith("Z") or item["observed_start"].endswith("+00:00")
        for item in response.json()
    )


def test_feedback_evidence_endpoint() -> None:
    response = client.get("/v1/investigations/investigation:pp-g-001/evidence/feedback")
    assert response.status_code == 200
    assert {item["evidence_id"] for item in response.json()} == {
        "feedback:theme:001",
        "feedback:distractor:001",
    }


def test_change_evidence_endpoint() -> None:
    response = client.get("/v1/investigations/investigation:pp-g-001/evidence/change")
    assert response.status_code == 200
    assert {item["evidence_id"] for item in response.json()} == {
        "change:flag:001",
        "change:distractor:001",
    }


def test_missing_investigation_returns_404() -> None:
    response = client.get("/v1/investigations/missing/evidence/change")
    assert response.status_code == 404
