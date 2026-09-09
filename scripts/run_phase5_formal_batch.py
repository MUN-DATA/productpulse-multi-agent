from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from app.baseline.budget import RunBudget
from app.baseline.openai_client import (
    OpenAIResponsesClient,
    SessionCostGuard,
    StructuredOutputValidationError,
)
from app.baseline.prompts import PROMPT_VERSION
from app.baseline.retry import RetryingStructuredCompletionClient, RetryPolicy
from app.baseline.runner import SingleAgentRunner
from app.baseline.structured_model import StructuredSingleAgentModel
from app.baseline.tool_registry import ToolRegistry
from app.config import Settings
from app.evaluation.direct_llm import DIRECT_LLM_PROMPT_VERSION, DirectLLMSanityModel
from app.evaluation.direct_runner import DirectLLMRunner
from app.evaluation.export import BaselineEvaluationRecord, export_baseline_record
from app.evaluation.formal_preflight import (
    FORMAL_MODEL,
    FORMAL_REASONING_EFFORT,
    build_formal_agent_preflight,
    validate_authorized_cost,
)
from app.evaluation.golden import GoldenScoringRepository
from app.evaluation.phase5 import EvaluationApproach, summarize_records
from app.evaluation.scoring import score_baseline_report
from app.evaluation.suite import load_phase5_suite
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import SourceType
from app.multi_agent.checkpoint import postgres_checkpointer
from app.multi_agent.no_reviewer import (
    NO_REVIEWER_PROMPT_VERSION,
    NoReviewerSynthesizer,
    StructuredNoReviewerModel,
    build_no_reviewer_graph,
)
from app.multi_agent.phase4_graph import build_review_and_hitl_graph
from app.multi_agent.phase4_runner import MultiAgentRunner
from app.multi_agent.planner import ExperimentPlanner
from app.multi_agent.review import EvidenceReviewer
from app.multi_agent.reviewer_prompts import REVIEWER_PROMPT_VERSION
from app.multi_agent.runtime import (
    NoAdditionalEvidenceFollowUpExecutor,
    build_default_investigation_graph,
)
from app.multi_agent.structured_reviewer import StructuredReviewerModel
from app.multi_agent.workflow import PostgresWorkflowWriter
from app.observability.trace import PostgresTraceRepository
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.investigation import InvestigationRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

MANIFEST_PATH = Path("evaluation/suites/phase5-v0.1.json")
RETRY_POLICY = RetryPolicy(max_attempts=2, backoff_seconds=0.5)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run one explicitly authorized Phase 5 formal evaluation batch."
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Required acknowledgement that this command makes paid API calls.",
    )
    parser.add_argument(
        "--approach",
        required=True,
        choices=[item.value for item in EvaluationApproach],
    )
    parser.add_argument(
        "--authorized-max-cost-usd",
        required=True,
        help="Explicit user-authorized hard cap for this process.",
    )
    parser.add_argument(
        "--case-id",
        action="append",
        dest="case_ids",
        help="Optional repeatable PP-G-NNN subset for cost-bounded chunks.",
    )
    parser.add_argument(
        "--initial-spent-usd",
        default="0",
        help="Verified cost from earlier chunks of the same authorized batch.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/evaluation/local/phase5/formal"),
    )
    return parser.parse_args()


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _tools(settings: Settings) -> ToolRegistry:
    return ToolRegistry(
        BehaviorTool(BehaviorRepository(settings)),
        FeedbackTool(FeedbackRepository(settings)),
        ChangeTool(ChangeRepository(settings)),
    )


def _client(settings: Settings, guard: SessionCostGuard):
    raw = OpenAIResponsesClient(
        settings.openai_api_key or "",
        FORMAL_MODEL,
        guard,
        reasoning_effort=FORMAL_REASONING_EFFORT,
        max_output_tokens=2600,
    )
    return RetryingStructuredCompletionClient(raw, RETRY_POLICY)


def _record(
    *,
    run_id: str,
    approach: EvaluationApproach,
    prompt_version: str,
    budget: RunBudget,
    golden,
    report: DiagnosisReport,
    selected_sources: list[SourceType],
    evidence_ids: set[str],
    used_steps: int,
    input_tokens: int,
    output_tokens: int,
    estimated_cost_usd: Decimal,
    latency_ms: int,
) -> BaselineEvaluationRecord:
    return BaselineEvaluationRecord(
        run_id=run_id,
        approach=approach.value,
        model_name=FORMAL_MODEL,
        prompt_version=prompt_version,
        data_snapshot_version=golden.data_snapshot_version,
        selected_sources=selected_sources,
        used_steps=used_steps,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=str(estimated_cost_usd),
        latency_ms=latency_ms,
        budget=BaselineEvaluationRecord.budget_payload(budget),
        report=report,
        deterministic_score=score_baseline_report(
            golden, selected_sources, evidence_ids, report
        ),
    )


def _run_direct(
    settings: Settings,
    client,
    budget: RunBudget,
    investigation_id: str,
    run_id: str,
):
    result = DirectLLMRunner(
        InvestigationRepository(settings),
        DirectLLMSanityModel(client, timeout_seconds=75),
        PostgresTraceRepository(settings, approach="direct_llm"),
        budget=budget,
        prompt_version=DIRECT_LLM_PROMPT_VERSION,
    ).run(investigation_id, run_id)
    return (
        result.report,
        [],
        set(),
        result.used_steps,
        result.input_tokens,
        result.output_tokens,
        result.estimated_cost_usd,
        result.latency_ms,
        DIRECT_LLM_PROMPT_VERSION,
    )


def _run_single(
    settings: Settings,
    client,
    budget: RunBudget,
    investigation_id: str,
    run_id: str,
):
    result = SingleAgentRunner(
        InvestigationRepository(settings),
        _tools(settings),
        StructuredSingleAgentModel(client, timeout_seconds=75),
        PostgresTraceRepository(settings, approach="single_agent"),
        budget=budget,
        prompt_version=PROMPT_VERSION,
    ).run(investigation_id, run_id)
    return (
        result.report,
        result.selected_sources,
        set(result.available_evidence_ids),
        result.used_steps,
        result.input_tokens,
        result.output_tokens,
        result.estimated_cost_usd,
        result.latency_ms,
        PROMPT_VERSION,
    )


def _run_graph(
    settings: Settings,
    client,
    budget: RunBudget,
    approach: EvaluationApproach,
    investigation_id: str,
    run_id: str,
    saver,
):
    thread_id = f"phase5-formal:{approach.value}:{investigation_id}:{_timestamp()}"
    if approach == EvaluationApproach.multi_agent:
        graph = build_review_and_hitl_graph(
            investigation_graph=build_default_investigation_graph(settings),
            reviewer=EvidenceReviewer(StructuredReviewerModel(client, timeout_seconds=75)),
            planner=ExperimentPlanner(),
            follow_up_executor=NoAdditionalEvidenceFollowUpExecutor(),
            workflow_writer=PostgresWorkflowWriter(settings),
            checkpointer=saver,
        )
        prompt_version = REVIEWER_PROMPT_VERSION
    else:
        graph = build_no_reviewer_graph(
            investigation_graph=build_default_investigation_graph(settings),
            synthesizer=NoReviewerSynthesizer(
                StructuredNoReviewerModel(client, timeout_seconds=75)
            ),
            checkpointer=saver,
        )
        prompt_version = NO_REVIEWER_PROMPT_VERSION

    try:
        result = MultiAgentRunner(
            graph=graph,
            traces=PostgresTraceRepository(settings, approach=approach.value),
            model_name=FORMAL_MODEL,
            prompt_version=prompt_version,
            budget=budget,
        ).run(investigation_id, thread_id=thread_id, run_id=run_id)
        report = DiagnosisReport.model_validate(result.state["report"])
        selected_sources = [
            SourceType(value) for value in result.state["routed_sources"]
        ]
        evidence_ids = {item["evidence_id"] for item in result.state["evidence"]}
        return (
            report,
            selected_sources,
            evidence_ids,
            len(result.state.get("model_usage", {})),
            result.input_tokens,
            result.output_tokens,
            result.estimated_cost_usd,
            result.latency_ms,
            prompt_version,
        )
    finally:
        saver.delete_thread(thread_id)


def main() -> int:
    args = parse_args()
    if not args.execute:
        raise SystemExit("Refusing paid calls without --execute")

    settings = Settings.from_env()
    settings.validate_model_configuration(FORMAL_MODEL)
    authorized_cost = validate_authorized_cost(
        args.authorized_max_cost_usd, settings.productpulse_max_cost_usd
    )
    try:
        initial_spent = Decimal(args.initial_spent_usd)
    except Exception as error:
        raise SystemExit("initial spent must be a decimal") from error
    if initial_spent < 0 or initial_spent > authorized_cost:
        raise SystemExit("initial spent must be within the authorized batch cap")
    suite = load_phase5_suite(MANIFEST_PATH)
    preflight = build_formal_agent_preflight(
        suite, max_cost_usd=str(authorized_cost)
    )
    all_case_ids = preflight.contracts[0].case_ids
    case_ids = args.case_ids or all_case_ids
    invalid = sorted(set(case_ids) - set(all_case_ids))
    if invalid or len(case_ids) != len(set(case_ids)):
        raise SystemExit(f"Invalid or duplicate formal case IDs: {invalid or case_ids}")

    approach = EvaluationApproach(args.approach)
    guard = SessionCostGuard(authorized_cost, initial_spent)
    budget = RunBudget(
        max_steps=8,
        max_input_tokens=40_000,
        max_output_tokens=5_000,
        max_cost_usd=authorized_cost,
        timeout_seconds=180,
    )
    client = _client(settings, guard)
    output_dir = args.output_dir / approach.value / _timestamp()
    output_dir.mkdir(parents=True, exist_ok=False)
    golden_repository = GoldenScoringRepository(settings)
    records: list[BaselineEvaluationRecord] = []
    outcomes: list[dict] = []

    with postgres_checkpointer(settings) as saver:
        for case_id in case_ids:
            investigation_id = f"investigation:{case_id.lower()}"
            run_id = f"phase5-formal:{approach.value}:{case_id.lower()}:{_timestamp()}"
            try:
                if approach == EvaluationApproach.direct_llm:
                    values = _run_direct(
                        settings, client, budget, investigation_id, run_id
                    )
                elif approach == EvaluationApproach.single_agent:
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
                export_baseline_record(record, output_dir / f"{case_id}.json")
                outcomes.append(
                    {
                        "case_id": case_id,
                        "completed": True,
                        "deterministic_passed": (
                            record.deterministic_score.deterministic_checks_passed
                        ),
                        "cost_usd": record.estimated_cost_usd,
                    }
                )
            except Exception as error:
                failure = {
                    "case_id": case_id,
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
                (output_dir / f"{case_id}-failure.json").write_text(
                    json.dumps(failure, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                outcomes.append(failure)

    manifest = {
        "suite_id": suite.suite_id,
        "suite_version": suite.suite_version,
        "approach": approach.value,
        "model": FORMAL_MODEL,
        "reasoning_effort": FORMAL_REASONING_EFFORT,
        "authorized_max_cost_usd": str(authorized_cost),
        "initial_spent_usd": str(initial_spent),
        "estimated_spent_usd": str(guard.spent_usd),
        "formal_case_ids": all_case_ids,
        "executed_case_ids": case_ids,
        "complete_case_set": case_ids == all_case_ids,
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
