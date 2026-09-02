from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from app.baseline.budget import RunBudget
from app.baseline.openai_client import OpenAIResponsesClient, SessionCostGuard
from app.baseline.retry import RetryingStructuredCompletionClient, RetryPolicy
from app.config import Settings
from app.evaluation.export import BaselineEvaluationRecord, export_baseline_record
from app.evaluation.golden import GoldenScoringRepository
from app.evaluation.scoring import score_baseline_report
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import SourceType
from app.multi_agent.checkpoint import postgres_checkpointer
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

SOL_MODEL = "gpt-5.6-sol"
FORMAL_CASES = [f"investigation:pp-g-{index:03d}" for index in range(1, 6)]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the explicitly authorized Phase 4 Sol five-case Multi-Agent batch."
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Required acknowledgement that this command makes paid API calls.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/evaluation/local/phase4"),
    )
    return parser.parse_args()


def timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def main() -> int:
    args = parse_args()
    if not args.execute:
        raise SystemExit("Refusing paid calls without --execute")

    settings = Settings.from_env()
    settings.validate_model_configuration(SOL_MODEL)
    guard = SessionCostGuard(settings.productpulse_max_cost_usd)
    budget = RunBudget(
        max_steps=4,
        max_input_tokens=40_000,
        max_output_tokens=5_000,
        max_cost_usd=settings.productpulse_max_cost_usd,
        timeout_seconds=180,
    )
    raw_client = OpenAIResponsesClient(
        settings.openai_api_key or "",
        SOL_MODEL,
        guard,
        reasoning_effort="low",
        max_output_tokens=2600,
    )
    client = RetryingStructuredCompletionClient(
        raw_client,
        RetryPolicy(max_attempts=2, backoff_seconds=0.5),
    )
    reviewer = EvidenceReviewer(
        StructuredReviewerModel(client, timeout_seconds=75)
    )
    output_dir = args.output_dir / timestamp()
    outcomes = []

    with postgres_checkpointer(settings) as saver:
        for investigation_id in FORMAL_CASES:
            case_key = investigation_id.rsplit(":", 1)[-1]
            thread_id = f"phase4:{case_key}:{timestamp()}"
            run_id = f"multi-agent:{case_key}:{timestamp()}"
            graph = build_review_and_hitl_graph(
                investigation_graph=build_default_investigation_graph(settings),
                reviewer=reviewer,
                planner=ExperimentPlanner(),
                follow_up_executor=NoAdditionalEvidenceFollowUpExecutor(),
                workflow_writer=PostgresWorkflowWriter(settings),
                checkpointer=saver,
            )
            try:
                result = MultiAgentRunner(
                    graph=graph,
                    traces=PostgresTraceRepository(
                        settings, approach="multi_agent"
                    ),
                    model_name=SOL_MODEL,
                    prompt_version=REVIEWER_PROMPT_VERSION,
                    budget=budget,
                ).run(
                    investigation_id,
                    thread_id=thread_id,
                    run_id=run_id,
                )
                report = DiagnosisReport.model_validate(result.state["report"])
                selected_sources = [
                    SourceType(value) for value in result.state["routed_sources"]
                ]
                evidence_ids = {
                    item["evidence_id"] for item in result.state["evidence"]
                }

                # Golden data is loaded only after the graph has finished or paused.
                golden = GoldenScoringRepository(settings).get_for_investigation(
                    investigation_id
                )
                score = score_baseline_report(
                    golden,
                    selected_sources,
                    evidence_ids,
                    report,
                )
                record = BaselineEvaluationRecord(
                    run_id=run_id,
                    approach="multi_agent",
                    model_name=SOL_MODEL,
                    prompt_version=REVIEWER_PROMPT_VERSION,
                    data_snapshot_version=golden.data_snapshot_version,
                    selected_sources=selected_sources,
                    used_steps=len(result.state.get("model_usage", {})),
                    input_tokens=result.input_tokens,
                    output_tokens=result.output_tokens,
                    estimated_cost_usd=str(result.estimated_cost_usd),
                    latency_ms=result.latency_ms,
                    budget=BaselineEvaluationRecord.budget_payload(budget),
                    report=report,
                    deterministic_score=score,
                )
                export_baseline_record(
                    record,
                    output_dir / f"sol-multi-agent-{golden.case_id}.json",
                )
                serializable_state = {
                    key: value
                    for key, value in result.state.items()
                    if key != "__interrupt__"
                }
                (output_dir / f"sol-multi-agent-{golden.case_id}-state.json").write_text(
                    json.dumps(serializable_state, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                outcomes.append(
                    {
                        "case": golden.case_id,
                        "run_status": result.status,
                        "passed": score.deterministic_checks_passed,
                        "cost_usd": str(result.estimated_cost_usd),
                    }
                )
            except Exception as error:
                outcomes.append(
                    {
                        "case": case_key,
                        "passed": False,
                        "error_type": type(error).__name__,
                    }
                )
            finally:
                saver.delete_thread(thread_id)

    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "model": SOL_MODEL,
        "prompt_version": REVIEWER_PROMPT_VERSION,
        "estimated_spent_usd": str(guard.spent_usd),
        "outcomes": outcomes,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if all(item["passed"] for item in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
