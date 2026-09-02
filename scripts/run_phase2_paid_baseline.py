from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import List

from app.baseline.budget import RunBudget
from app.baseline.openai_client import OpenAIResponsesClient, SessionCostGuard
from app.baseline.prompts import PROMPT_VERSION
from app.baseline.retry import RetryingStructuredCompletionClient, RetryPolicy
from app.baseline.runner import SingleAgentRunner
from app.baseline.structured_model import StructuredSingleAgentModel
from app.baseline.tool_registry import ToolRegistry
from app.config import Settings
from app.evaluation.export import BaselineEvaluationRecord, export_baseline_record
from app.evaluation.golden import GoldenScoringRepository
from app.evaluation.scoring import score_baseline_report
from app.observability.trace import PostgresTraceRepository
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.investigation import InvestigationRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

LUNA_MODEL = "gpt-5.6-luna"
SOL_MODEL = "gpt-5.6-sol"
SMOKE_CASE = "investigation:pp-g-003"
FORMAL_CASES = [f"investigation:pp-g-{index:03d}" for index in range(1, 6)]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the approved Phase 2 Luna smoke and Sol five-case baseline."
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Required acknowledgement that this command makes paid API calls.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/evaluation/local/phase2"),
    )
    parser.add_argument(
        "--resume-smoke-record",
        type=Path,
        help="Reuse and re-score a completed Luna PP-G-003 record before running Sol.",
    )
    return parser.parse_args()


def tools(settings: Settings) -> ToolRegistry:
    return ToolRegistry(
        BehaviorTool(BehaviorRepository(settings)),
        FeedbackTool(FeedbackRepository(settings)),
        ChangeTool(ChangeRepository(settings)),
    )


def runner(
    settings: Settings,
    model_name: str,
    guard: SessionCostGuard,
    budget: RunBudget,
) -> SingleAgentRunner:
    raw_client = OpenAIResponsesClient(
        settings.openai_api_key or "",
        model_name,
        guard,
        reasoning_effort="low",
        max_output_tokens=2200,
    )
    retrying_client = RetryingStructuredCompletionClient(
        raw_client,
        RetryPolicy(max_attempts=2, backoff_seconds=0.5),
    )
    return SingleAgentRunner(
        InvestigationRepository(settings),
        tools(settings),
        StructuredSingleAgentModel(retrying_client, timeout_seconds=60),
        PostgresTraceRepository(settings),
        budget=budget,
        prompt_version=PROMPT_VERSION,
        is_dry_run=False,
    )


def execute_case(
    settings: Settings,
    model_name: str,
    investigation_id: str,
    guard: SessionCostGuard,
    budget: RunBudget,
    output_dir: Path,
    label: str,
) -> bool:
    run_id = f"phase2:{label}:{investigation_id.rsplit(':', 1)[-1]}:{_timestamp()}"
    result = runner(settings, model_name, guard, budget).run(investigation_id, run_id)

    # Golden truth is loaded only after the Agent run has finished.
    golden = GoldenScoringRepository(settings).get_for_investigation(investigation_id)
    score = score_baseline_report(
        golden,
        result.selected_sources,
        set(result.available_evidence_ids),
        result.report,
    )
    record = BaselineEvaluationRecord(
        run_id=result.run_id,
        approach="single_agent",
        model_name=model_name,
        prompt_version=PROMPT_VERSION,
        data_snapshot_version=golden.data_snapshot_version,
        selected_sources=result.selected_sources,
        used_steps=result.used_steps,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        estimated_cost_usd=str(result.estimated_cost_usd),
        latency_ms=result.latency_ms,
        budget=BaselineEvaluationRecord.budget_payload(budget),
        report=result.report,
        deterministic_score=score,
    )
    export_baseline_record(record, output_dir / f"{label}-{golden.case_id}.json")
    return score.deterministic_checks_passed


def validate_resumed_smoke(settings: Settings, path: Path) -> BaselineEvaluationRecord:
    record = BaselineEvaluationRecord.model_validate_json(path.read_text(encoding="utf-8"))
    if record.model_name != LUNA_MODEL:
        raise ValueError("Resumed smoke record must use gpt-5.6-luna")
    if record.prompt_version != PROMPT_VERSION:
        raise ValueError("Resumed smoke record has a different prompt version")
    if record.report.investigation_id != SMOKE_CASE:
        raise ValueError("Resumed smoke record must be PP-G-003")

    available_ids = {
        item.evidence_id
        for source in record.selected_sources
        for item in tools(settings).execute(source, SMOKE_CASE)
    }
    golden = GoldenScoringRepository(settings).get_for_investigation(SMOKE_CASE)
    record.deterministic_score = score_baseline_report(
        golden,
        record.selected_sources,
        available_ids,
        record.report,
    )
    export_baseline_record(record, path)
    return record


def main() -> int:
    args = parse_args()
    if not args.execute:
        raise SystemExit("Refusing paid calls without --execute")

    settings = Settings.from_env()
    settings.validate_model_configuration(LUNA_MODEL)
    settings.validate_model_configuration(SOL_MODEL)
    resumed_record = (
        validate_resumed_smoke(settings, args.resume_smoke_record)
        if args.resume_smoke_record
        else None
    )
    initial_spent = (
        Decimal(resumed_record.estimated_cost_usd) if resumed_record else Decimal("0")
    )
    guard = SessionCostGuard(settings.productpulse_max_cost_usd, initial_spent)
    budget = RunBudget(
        max_steps=8,
        max_input_tokens=30_000,
        max_output_tokens=5_000,
        max_cost_usd=settings.productpulse_max_cost_usd,
        timeout_seconds=180,
    )
    batch_dir = (
        args.resume_smoke_record.parent
        if args.resume_smoke_record
        else args.output_dir / _timestamp()
    )
    outcomes: List[dict] = []

    try:
        smoke_passed = (
            resumed_record.deterministic_score.deterministic_checks_passed
            if resumed_record
            else execute_case(
                settings,
                LUNA_MODEL,
                SMOKE_CASE,
                guard,
                budget,
                batch_dir,
                "luna-smoke",
            )
        )
        outcomes.append({"case": SMOKE_CASE, "model": LUNA_MODEL, "passed": smoke_passed})
        if not smoke_passed:
            raise RuntimeError("Luna smoke failed deterministic checks; Sol run was not started")

        for investigation_id in FORMAL_CASES:
            try:
                passed = execute_case(
                    settings,
                    SOL_MODEL,
                    investigation_id,
                    guard,
                    budget,
                    batch_dir,
                    "sol-baseline",
                )
                outcomes.append(
                    {"case": investigation_id, "model": SOL_MODEL, "passed": passed}
                )
            except Exception as error:
                outcomes.append(
                    {
                        "case": investigation_id,
                        "model": SOL_MODEL,
                        "passed": False,
                        "error_type": type(error).__name__,
                    }
                )
    finally:
        batch_dir.mkdir(parents=True, exist_ok=True)
        manifest = {
            "prompt_version": PROMPT_VERSION,
            "max_cost_usd": str(settings.productpulse_max_cost_usd),
            "estimated_spent_usd": str(guard.spent_usd),
            "outcomes": outcomes,
        }
        (batch_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if all(item["passed"] for item in outcomes) else 1


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


if __name__ == "__main__":
    raise SystemExit(main())
