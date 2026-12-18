from __future__ import annotations

import argparse
import json
from decimal import Decimal
from pathlib import Path

from run_phase5_formal_batch import _client, _record, _run_graph, _run_single, _timestamp

from app.baseline.budget import RunBudget
from app.baseline.openai_client import SessionCostGuard, StructuredOutputValidationError
from app.config import Settings
from app.evaluation.export import BaselineEvaluationRecord, export_baseline_record
from app.evaluation.formal_preflight import FORMAL_MODEL, validate_authorized_cost
from app.evaluation.golden import GoldenScoringRepository
from app.evaluation.holdout import load_holdout_suite
from app.evaluation.holdout_preflight import (
    assert_holdout_database_ready,
    build_holdout_preflight,
)
from app.evaluation.phase5 import EvaluationApproach, summarize_records
from app.multi_agent.checkpoint import postgres_checkpointer

MANIFEST_PATH = Path("evaluation/suites/holdout-v0.1.json")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run one explicitly authorized ProductPulse holdout approach."
    )
    parser.add_argument("--execute", action="store_true")
    parser.add_argument(
        "--approach", required=True, choices=["single_agent", "no_reviewer"]
    )
    parser.add_argument("--authorized-max-cost-usd", required=True)
    parser.add_argument("--initial-spent-usd", default="0")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/evaluation/local/holdout-v0.1"),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    suite = load_holdout_suite(MANIFEST_PATH)
    preflight = build_holdout_preflight(suite, max_cost_usd=args.authorized_max_cost_usd)
    if not args.execute:
        print(preflight.model_dump_json(indent=2))
        raise SystemExit("Dry run only: refusing paid calls without --execute")

    settings = Settings.from_env()
    settings.validate_model_configuration(FORMAL_MODEL)
    assert_holdout_database_ready(settings, suite)
    authorized = validate_authorized_cost(
        args.authorized_max_cost_usd, settings.productpulse_max_cost_usd
    )
    initial_spent = Decimal(args.initial_spent_usd)
    if initial_spent < 0 or initial_spent > authorized:
        raise SystemExit("initial spent must be within the authorized approach cap")

    approach = EvaluationApproach(args.approach)
    guard = SessionCostGuard(authorized, initial_spent)
    budget = RunBudget(
        max_steps=8,
        max_input_tokens=40_000,
        max_output_tokens=5_000,
        max_cost_usd=authorized,
        timeout_seconds=180,
    )
    client = _client(settings, guard)
    output_dir = args.output_dir / approach.value / _timestamp()
    output_dir.mkdir(parents=True, exist_ok=False)
    golden_repository = GoldenScoringRepository(settings)
    records: list[BaselineEvaluationRecord] = []
    outcomes: list[dict] = []

    with postgres_checkpointer(settings) as saver:
        for repetition in range(1, suite.repetitions_per_case + 1):
            for case in suite.cases:
                run_id = (
                    f"holdout-v0.1:{approach.value}:{case.case_id.lower()}:"
                    f"r{repetition}:{_timestamp()}"
                )
                investigation_id = f"investigation:{case.case_id.lower()}"
                try:
                    if approach == EvaluationApproach.single_agent:
                        values = _run_single(
                            settings, client, budget, investigation_id, run_id
                        )
                    else:
                        values = _run_graph(
                            settings,
                            client,
                            budget,
                            approach,
                            investigation_id,
                            run_id,
                            saver,
                        )
                    golden = golden_repository.get_for_investigation(investigation_id)
                    record = _record(
                        run_id=run_id,
                        approach=approach,
                        prompt_version=values[8],
                        budget=budget,
                        golden=golden,
                        report=values[0],
                        selected_sources=values[1],
                        evidence_ids=values[2],
                        used_steps=values[3],
                        input_tokens=values[4],
                        output_tokens=values[5],
                        estimated_cost_usd=values[6],
                        latency_ms=values[7],
                    )
                    records.append(record)
                    export_baseline_record(
                        record, output_dir / f"{case.case_id}-r{repetition}.json"
                    )
                    outcomes.append(
                        {
                            "case_id": case.case_id,
                            "repetition": repetition,
                            "completed": True,
                            "deterministic_passed": (
                                record.deterministic_score.deterministic_checks_passed
                            ),
                            "cost_usd": record.estimated_cost_usd,
                        }
                    )
                except Exception as error:
                    failure = {
                        "case_id": case.case_id,
                        "repetition": repetition,
                        "completed": False,
                        "error_type": type(error).__name__,
                        "error_message": str(error)[:1000],
                    }
                    usage = getattr(error, "usage", None)
                    if usage is not None:
                        failure["billable_usage"] = {
                            "input_tokens": usage.input_tokens,
                            "output_tokens": usage.output_tokens,
                            "estimated_cost_usd": str(usage.estimated_cost_usd),
                        }
                    if isinstance(error, StructuredOutputValidationError):
                        failure["raw_output"] = error.raw_output
                    (output_dir / f"{case.case_id}-r{repetition}-failure.json").write_text(
                        json.dumps(failure, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    outcomes.append(failure)

    manifest = {
        "suite_id": suite.suite_id,
        "suite_version": suite.suite_version,
        "approach": approach.value,
        "model": suite.model_name,
        "repetitions_per_case": suite.repetitions_per_case,
        "authorized_max_cost_usd": str(authorized),
        "initial_spent_usd": str(initial_spent),
        "estimated_spent_usd": str(guard.spent_usd),
        "configuration_frozen_at": suite.configuration_frozen_at,
        "outcomes": outcomes,
        "summary": summarize_records(approach, records).model_dump(mode="json"),
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if all(item["completed"] for item in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
