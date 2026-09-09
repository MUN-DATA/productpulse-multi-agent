from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.config import Settings
from app.evaluation.formal_preflight import build_formal_agent_preflight
from app.evaluation.golden import GoldenScoringRepository
from app.evaluation.suite import load_phase5_suite

DEFAULT_MANIFEST = Path("evaluation/suites/phase5-v0.1.json")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Validate the Phase 5 formal comparison contract and database snapshots "
            "without making paid model calls."
        )
    )
    parser.add_argument("manifest", nargs="?", type=Path, default=DEFAULT_MANIFEST)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    settings = Settings.from_env()
    suite = load_phase5_suite(args.manifest)
    preflight = build_formal_agent_preflight(
        suite,
        max_cost_usd=str(settings.productpulse_max_cost_usd),
    )

    expected_snapshots = preflight.contracts[0].data_snapshot_versions
    repository = GoldenScoringRepository(settings)
    actual_snapshots = {
        case_id: repository.get_for_investigation(
            f"investigation:{case_id.lower()}"
        ).data_snapshot_version
        for case_id in preflight.contracts[0].case_ids
    }
    if actual_snapshots != expected_snapshots:
        raise SystemExit("database Golden snapshots do not match the frozen suite")

    print(
        json.dumps(
            {
                "suite_id": preflight.suite_id,
                "suite_version": preflight.suite_version,
                "case_count": len(preflight.contracts[0].case_ids),
                "approaches": [item.approach.value for item in preflight.contracts],
                "model": preflight.contracts[0].model_name,
                "reasoning_effort": preflight.contracts[0].reasoning_effort,
                "batch_max_cost_usd": preflight.batch_max_cost_usd,
                "per_run_max_cost_usd": preflight.contracts[0].run_budget.max_cost_usd,
                "snapshots_match_database": True,
                "paid_model_calls": 0,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
