from pathlib import Path

from app.evaluation.holdout2 import load_holdout2_manifest
from app.evaluation.holdout2_preflight import build_holdout2_preflight


def test_holdout2_preflight_separates_runs_calls_and_agents() -> None:
    report = build_holdout2_preflight(
        load_holdout2_manifest(Path("evaluation/suites/holdout-v0.2.json"))
    )

    assert report.independent_case_count == 36
    assert report.workflow_case_runs == 216
    assert report.case_runs_per_approach == 108
    assert report.base_model_calls == 324
    assert report.retry_bounded_model_call_upper == 648
    assert report.professional_agent_calls == 324
    assert report.tool_calls == 648
    assert report.runtime_event_counts == {
        "behavior_specs": 72,
        "feedback_records": 72,
        "change_records": 72,
        "product_events": 65904,
    }
    assert report.cost_estimate.estimated_input_tokens > 300_000
    assert report.cost_estimate.estimated_output_tokens > 250_000
    assert report.paid_client_created is False
