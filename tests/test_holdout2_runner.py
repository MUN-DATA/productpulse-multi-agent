from __future__ import annotations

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
    assert '"workflow_case_runs": 216' in result.stdout
    assert "refusing paid calls without --execute" in result.stderr
