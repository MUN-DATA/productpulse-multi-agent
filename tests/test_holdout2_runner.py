from __future__ import annotations

import json
import subprocess
import sys


def test_holdout2_runner_refuses_paid_calls_without_execute() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "scripts/run_holdout2_batch.py",
            "--approach",
            "single_agent",
            "--approach-max-cost-usd",
            "5.10",
            "--total-max-cost-usd",
            "9.70",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    plan = json.loads(result.stdout)
    assert plan["workflow_case_runs"] == 216
    assert plan["frozen_assets_verified"] is False
    assert plan["paid_client_created"] is False
    assert "refusing paid calls without --execute" in result.stderr


def test_execute_requires_frozen_preflight_before_settings(monkeypatch):
    from argparse import Namespace

    import pytest

    from scripts import run_holdout2_batch as runner

    monkeypatch.setattr(
        runner, "parse_args", lambda: Namespace(execute=True, authorization_reference="test-only")
    )

    def blocked(*_args, **_kwargs):
        raise RuntimeError("frozen asset drift")

    def forbidden():
        raise AssertionError("must not reach settings or paid client")

    monkeypatch.setattr(runner, "build_holdout2_preflight", blocked)
    monkeypatch.setattr(runner.Settings, "from_env", forbidden)
    with pytest.raises(RuntimeError, match="frozen asset drift"):
        runner.main()
