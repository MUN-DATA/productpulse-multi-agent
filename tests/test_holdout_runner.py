from __future__ import annotations

import subprocess
import sys


def test_holdout_runner_refuses_paid_calls_without_execute() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "scripts/run_holdout_batch.py",
            "--approach",
            "single_agent",
            "--authorized-max-cost-usd",
            "1.00",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert '"planned_model_calls": 48' in result.stdout
    assert "refusing paid calls without --execute" in result.stderr
