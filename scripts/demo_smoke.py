from __future__ import annotations

import json
import os
import urllib.request


def get_json(base_url: str, path: str):
    with urllib.request.urlopen(f"{base_url}{path}", timeout=5) as response:
        return json.load(response)


def post_json(base_url: str, path: str, payload: dict):
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def main() -> None:
    base_url = os.getenv("PRODUCTPULSE_BASE_URL", "http://127.0.0.1:8000")
    health = get_json(base_url, "/ready")
    opportunity = get_json(
        base_url,
        "/v1/opportunities/investigation:pp-o-001/signals",
    )
    release = get_json(
        base_url,
        "/v1/releases/investigation:pp-l-003/signals",
    )
    opportunity_result = post_json(
        base_url,
        "/v1/opportunities/score",
        {
            "task": {
                "task_kind": "opportunity_discovery",
                "investigation_id": "investigation:pp-o-001",
                "query": "Rank the synthetic opportunity candidates.",
                "metric_key": "workflow_completion_rate",
                "observation_start": "2026-09-01T00:00:00Z",
                "observation_end": "2026-09-08T00:00:00Z",
                "comparison_start": "2026-08-25T00:00:00Z",
                "comparison_end": "2026-09-01T00:00:00Z",
                "requested_scope": {"platforms": ["web"]},
                "requested_action": "draft_opportunity",
                "data_snapshot_version": "synthetic-v0.1-pp-o-001",
            },
            "candidates": opportunity,
        },
    )
    release_result = post_json(
        base_url,
        "/v1/releases/assess",
        {
            "task": {
                "task_kind": "pre_release_risk_review",
                "investigation_id": "investigation:pp-l-003",
                "query": "Assess the synthetic payment release.",
                "metric_key": "payment_success_rate",
                "observation_start": "2026-09-01T00:00:00Z",
                "observation_end": "2026-09-08T00:00:00Z",
                "comparison_start": "2026-08-25T00:00:00Z",
                "comparison_end": "2026-09-01T00:00:00Z",
                "requested_scope": {"platforms": ["android"]},
                "requested_action": "draft_release_checklist",
                "data_snapshot_version": "synthetic-v0.1-pp-l-003",
            },
            "release": release,
        },
    )
    print(
        json.dumps(
            {
                "readiness": health,
                "opportunity_recommendation": opportunity_result[
                    "recommended_candidate_id"
                ],
                "opportunity_requires_approval": opportunity_result[
                    "requires_human_approval"
                ],
                "release_candidate": release_result["release_candidate_id"],
                "release_readiness": release_result["readiness"],
                "release_requires_approval": release_result["requires_human_approval"],
                "release_blocking_reasons": release_result["blocking_reasons"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
