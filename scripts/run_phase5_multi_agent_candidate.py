from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from app.baseline.budget import RunBudget
from app.baseline.openai_client import (
    OpenAIResponsesClient,
    SessionCostGuard,
    StructuredOutputValidationError,
)
from app.baseline.retry import RetryingStructuredCompletionClient, RetryPolicy
from app.config import Settings
from app.evaluation.export import BaselineEvaluationRecord, export_baseline_record
from app.evaluation.golden import GoldenScoringRepository
from app.evaluation.phase5 import (
    PHASE5_PROTOCOL_VERSION,
    PHASE5_TOOL_CONTRACT_VERSION,
    EvaluationApproach,
    FrozenRunBudget,
    Phase5EvaluationContract,
    RetryContract,
    diagnosis_schema_sha256,
)
from app.evaluation.scoring import score_baseline_report
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import SourceType
from app.multi_agent.checkpoint import postgres_checkpointer
from app.multi_agent.phase4_graph import (
    FOLLOW_UP_ROUTING_POLICY_VERSION,
    build_review_and_hitl_graph,
)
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
REASONING_EFFORT = "low"
FORMAL_CASES = [f"investigation:pp-g-{index:03d}" for index in range(1, 6)]
RETRY_POLICY = RetryPolicy(max_attempts=2, backoff_seconds=0.5)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the explicitly authorized Phase 5 Reviewer candidate five-case "
            "candidate gate. This is not the complete Phase 5 comparison."
        )
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Required acknowledgement that this command makes paid API calls.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/evaluation/local/phase5/multi-agent-candidate"),
    )
    return parser.parse_args()


def timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def main() -> int:
    args = parse_args()
    if not args.execute:
        raise SystemExit("Refusing paid calls without --execute")
    if REVIEWER_PROMPT_VERSION != "multi-agent-reviewer-v0.3":
        raise SystemExit("Phase 5 candidate gate requires Reviewer v0.3")

    settings = Settings.from_env()
    settings.validate_model_configuration(SOL_MODEL)
    guard = SessionCostGuard(settings.productpulse_max_cost_usd)
    budget = RunBudget(
        max_steps=8,
        max_input_tokens=40_000,
        max_output_tokens=5_000,
        max_cost_usd=settings.productpulse_max_cost_usd,
        timeout_seconds=180,
    )
    golden_repository = GoldenScoringRepository(settings)
    golden_specs = {
        spec.case_id: spec
        for spec in (
            golden_repository.get_for_investigation(investigation_id)
            for investigation_id in FORMAL_CASES
        )
    }
    contract = Phase5EvaluationContract(
        approach=EvaluationApproach.multi_agent,
        model_name=SOL_MODEL,
        reasoning_effort=REASONING_EFFORT,
        tool_contract_version=PHASE5_TOOL_CONTRACT_VERSION,
        output_schema_sha256=diagnosis_schema_sha256(),
        case_ids=list(golden_specs),
        data_snapshot_versions={
            case_id: spec.data_snapshot_version
            for case_id, spec in golden_specs.items()
        },
        run_budget=FrozenRunBudget.from_budget(budget),
        retry=RetryContract(
            max_attempts=RETRY_POLICY.max_attempts,
            backoff_seconds=RETRY_POLICY.backoff_seconds,
        ),
        tools_enabled=True,
        internal_data_enabled=True,
        reviewer_enabled=True,
    )
    raw_client = OpenAIResponsesClient(
        settings.openai_api_key or "",
        SOL_MODEL,
        guard,
        reasoning_effort=REASONING_EFFORT,
        max_output_tokens=2600,
    )
    client = RetryingStructuredCompletionClient(raw_client, RETRY_POLICY)
    reviewer = EvidenceReviewer(StructuredReviewerModel(client, timeout_seconds=75))
    output_dir = args.output_dir / timestamp()
    outcomes: list[dict] = []
    candidate_version = REVIEWER_PROMPT_VERSION.rsplit("-", 1)[-1]

    with postgres_checkpointer(settings) as saver:
        for investigation_id in FORMAL_CASES:
            case_key = investigation_id.rsplit(":", 1)[-1]
            thread_id = f"phase5-candidate:{case_key}:{timestamp()}"
            run_id = f"multi-agent-{candidate_version}:{case_key}:{timestamp()}"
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
                    traces=PostgresTraceRepository(settings, approach="multi_agent"),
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

                # Golden truth is evaluator-only and is never passed into the graph.
                golden = golden_specs[case_key.upper()]
                score = score_baseline_report(
                    golden,
                    selected_sources,
                    evidence_ids,
                    report,
                )
                record = BaselineEvaluationRecord(
                    run_id=run_id,
                    approach=EvaluationApproach.multi_agent.value,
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
                    output_dir
                    / f"sol-multi-agent-{candidate_version}-{golden.case_id}.json",
                )
                outcomes.append(
                    {
                        "case": golden.case_id,
                        "run_status": result.status,
                        "deterministic_passed": score.deterministic_checks_passed,
                        "semantic_review_status": "pending",
                        "cost_usd": str(result.estimated_cost_usd),
                    }
                )
            except Exception as error:
                outcome = {
                    "case": case_key.upper(),
                    "deterministic_passed": False,
                    "semantic_review_status": "not_available",
                    "error_type": type(error).__name__,
                }
                if isinstance(error, StructuredOutputValidationError):
                    outcome["cost_usd"] = str(error.usage.estimated_cost_usd)
                    output_dir.mkdir(parents=True, exist_ok=True)
                    invalid_record = {
                        "case": case_key.upper(),
                        "approach": EvaluationApproach.multi_agent.value,
                        "model": SOL_MODEL,
                        "prompt_version": REVIEWER_PROMPT_VERSION,
                        "error_type": type(error).__name__,
                        "error_message": str(error),
                        "usage": {
                            "input_tokens": error.usage.input_tokens,
                            "output_tokens": error.usage.output_tokens,
                            "estimated_cost_usd": str(error.usage.estimated_cost_usd),
                        },
                        "raw_output": error.raw_output,
                    }
                    (output_dir / f"invalid-{case_key.upper()}.json").write_text(
                        json.dumps(invalid_record, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                outcomes.append(outcome)
            finally:
                saver.delete_thread(thread_id)

    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "protocol_version": PHASE5_PROTOCOL_VERSION,
        "candidate_gate_only": True,
        "contract": contract.model_dump(mode="json"),
        "prompt_version": REVIEWER_PROMPT_VERSION,
        "follow_up_routing_policy_version": FOLLOW_UP_ROUTING_POLICY_VERSION,
        "estimated_spent_usd": str(guard.spent_usd),
        "manual_review_required": True,
        "outcomes": outcomes,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if all(item["deterministic_passed"] for item in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
