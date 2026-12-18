from pathlib import Path

import pytest

from app.evaluation.holdout2 import (
    FrozenAssetDigests,
    environment_versions,
    load_holdout2_manifest,
    sha256_file,
)
from app.evaluation.holdout2_preflight import assert_frozen_assets, build_holdout2_plan


def test_holdout2_preflight_separates_runs_calls_and_agents() -> None:
    report = build_holdout2_plan(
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
    assert "frozen_asset_hashes" not in report.model_dump()


def test_frozen_preflight_blocks_changes_without_refreezing_history(tmp_path):
    import platform

    files = ("app/model.py", "scripts/runner.py", "pyproject.toml")
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# original\n")
    lock = FrozenAssetDigests(
        schema_version="0.2",
        suite_id="productpulse-independent-holdout-pp-h2",
        python_version=platform.python_version(),
        package_versions=environment_versions(),
        files_sha256={name: sha256_file(tmp_path / name) for name in files},
    )
    assert assert_frozen_assets(tmp_path, lock) == lock.files_sha256
    (tmp_path / files[0]).write_text("# changed\n")
    with pytest.raises(RuntimeError, match="frozen asset drift"):
        assert_frozen_assets(tmp_path, lock)
