from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from app.baseline.budget import RunBudget
from app.baseline.openai_client import SessionCostGuard
from app.baseline.prompts import PROMPT_VERSION
from app.baseline.runner import SingleAgentGovernanceError, SingleAgentRunner
from app.baseline.structured_model import StructuredSingleAgentModel
from app.baseline.tool_registry import ToolRegistry
from app.config import Settings
from app.evaluation.formal_preflight import (
    FORMAL_MODEL,
    validate_authorized_cost,
)
from app.evaluation.holdout2 import Holdout2Case, load_holdout2_manifest
from app.evaluation.holdout2_execution import (
    AuditPersistenceError,
    RunJournal,
    frozen_run_budget,
    make_run_client,
)
from app.evaluation.holdout2_preflight import (
    assert_holdout2_database_ready,
    build_holdout2_plan,
    build_holdout2_preflight,
)
from app.evaluation.holdout2_scoring import (
    GovernanceStage,
    Holdout2RunRecord,
    report_role_assignments,
    score_holdout2_stage,
    summarize_holdout2_records,
)
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import SourceType
from app.multi_agent.checkpoint import postgres_checkpointer
from app.multi_agent.no_reviewer import (
    NO_REVIEWER_PROMPT_VERSION,
    NoReviewerSynthesis,
    NoReviewerSynthesizer,
    StructuredNoReviewerModel,
    build_no_reviewer_graph,
)
from app.multi_agent.phase4_runner import MultiAgentRunner
from app.multi_agent.runtime import build_default_investigation_graph
from app.observability.trace import PostgresTraceRepository
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.investigation import InvestigationRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

MANIFEST_PATH = Path("evaluation/suites/holdout-v0.2.json")


def _timestamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _tools(settings, observer=None):
    return ToolRegistry(
        BehaviorTool(BehaviorRepository(settings)),
        FeedbackTool(FeedbackRepository(settings)),
        ChangeTool(ChangeRepository(settings)),
        event_observer=observer,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run one explicitly authorized frozen PP-H2 approach batch."
    )
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--approach", required=True, choices=["single_agent", "no_reviewer"])
    parser.add_argument("--authorization-reference")
    parser.add_argument("--approach-max-cost-usd", required=True)
    parser.add_argument("--total-max-cost-usd", required=True)
    parser.add_argument("--initial-approach-spent-usd", default="0")
    parser.add_argument("--initial-total-spent-usd", default="0")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/evaluation/local/holdout-v0.2"),
    )
    return parser.parse_args()


def _raw_report(
    case: Holdout2Case,
    synthesis: NoReviewerSynthesis,
) -> DiagnosisReport:
    return DiagnosisReport(
        investigation_id=case.investigation.investigation_id,
        anomaly_summary=synthesis.anomaly_summary,
        affected_scope=synthesis.affected_scope,
        hypotheses=synthesis.hypotheses,
        known_facts=synthesis.known_facts,
        unknowns=synthesis.unknowns,
        validation_plan=synthesis.validation_plan,
        # Synthesis has no model HITL decision field. False is only a projection
        # placeholder; raw/pre HITL scores are explicitly not assessable.
        requires_human_approval=False,
    )


def _scores(
    case: Holdout2Case,
    *,
    raw: DiagnosisReport,
    pre: DiagnosisReport,
    final: DiagnosisReport | None,
    selected_sources: list[SourceType],
    available_ids: set[str],
    raw_roles,
    final_roles,
    raw_hitl_assessable: bool = True,
):
    return [
        score_holdout2_stage(
            case,
            stage=GovernanceStage.raw_model,
            report=raw,
            selected_sources=selected_sources,
            available_evidence_ids=available_ids,
            role_assignments=raw_roles,
            hitl_assessable=raw_hitl_assessable,
        ),
        score_holdout2_stage(
            case,
            stage=GovernanceStage.pre_governance,
            report=pre,
            selected_sources=selected_sources,
            available_evidence_ids=available_ids,
            role_assignments=raw_roles,
            hitl_assessable=raw_hitl_assessable,
        ),
        score_holdout2_stage(
            case,
            stage=GovernanceStage.governed_final,
            report=final,
            selected_sources=selected_sources,
            available_evidence_ids=available_ids,
            role_assignments=final_roles,
        ),
    ]


def _run_single(
    settings: Settings,
    client,
    budget: RunBudget,
    case: Holdout2Case,
    repetition: int,
    *,
    run_id: str | None = None,
    journal: RunJournal | None = None,
    provider_timeout_seconds: int = 75,
) -> Holdout2RunRecord:
    run_id = run_id or f"holdout2:single_agent:{case.case_id.lower()}:r{repetition}:{_timestamp()}"
    started = time.monotonic()
    try:
        result = SingleAgentRunner(
            InvestigationRepository(settings),
            _tools(settings, journal.observe if journal else None),
            StructuredSingleAgentModel(client, timeout_seconds=provider_timeout_seconds),
            PostgresTraceRepository(settings, approach="single_agent"),
            budget=budget,
            prompt_version=PROMPT_VERSION,
        ).run(case.investigation.investigation_id, run_id)
        roles = report_role_assignments(result.report)
        return Holdout2RunRecord(
            run_id=run_id,
            case_id=case.case_id,
            repetition=repetition,
            approach="single_agent",
            status="completed",
            model_call_count=result.model_call_count,
            professional_agent_call_count=0,
            tool_call_count=len(result.selected_sources),
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            estimated_cost_usd=str(result.estimated_cost_usd),
            latency_ms=result.latency_ms,
            selected_sources=result.selected_sources,
            available_evidence_ids=result.available_evidence_ids,
            raw_model_output=result.report,
            raw_structured_output=result.report.model_dump(mode="json"),
            pre_governance_output=result.report,
            governed_final_output=result.report,
            raw_role_assignments=roles,
            governed_role_assignments=roles,
            governance_events=[],
            stage_scores=_scores(
                case,
                raw=result.report,
                pre=result.report,
                final=result.report,
                selected_sources=result.selected_sources,
                available_ids=set(result.available_evidence_ids),
                raw_roles=roles,
                final_roles=roles,
            ),
        )
    except SingleAgentGovernanceError as error:
        available_ids = {item.evidence_id for item in error.evidence}
        raw_roles = report_role_assignments(error.report)
        return Holdout2RunRecord(
            run_id=run_id,
            case_id=case.case_id,
            repetition=repetition,
            approach="single_agent",
            status="governance_rejected",
            model_call_count=error.model_call_count,
            professional_agent_call_count=0,
            tool_call_count=len(error.selected_sources),
            input_tokens=error.input_tokens,
            output_tokens=error.output_tokens,
            estimated_cost_usd=str(error.estimated_cost_usd),
            latency_ms=max(0, int((time.monotonic() - started) * 1000)),
            selected_sources=error.selected_sources,
            available_evidence_ids=sorted(available_ids),
            raw_model_output=error.report,
            raw_structured_output=error.report.model_dump(mode="json"),
            pre_governance_output=error.report,
            governed_final_output=None,
            raw_role_assignments=raw_roles,
            governed_role_assignments={},
            governance_events=[
                {
                    "type": "fail_closed",
                    "policy": "evidence-role-v0.2-fail-closed",
                    "reason": str(error),
                }
            ],
            stage_scores=_scores(
                case,
                raw=error.report,
                pre=error.report,
                final=None,
                selected_sources=error.selected_sources,
                available_ids=available_ids,
                raw_roles=raw_roles,
                final_roles={},
            ),
            error_type=type(error).__name__,
            error_message=str(error),
        )


def _run_no_reviewer(
    settings: Settings,
    client,
    budget: RunBudget,
    case: Holdout2Case,
    repetition: int,
    saver,
    *,
    run_id: str | None = None,
    journal: RunJournal | None = None,
    provider_timeout_seconds: int = 75,
) -> Holdout2RunRecord:
    run_id = run_id or f"holdout2:no_reviewer:{case.case_id.lower()}:r{repetition}:{_timestamp()}"
    thread_id = f"{run_id}:thread"
    graph = build_no_reviewer_graph(
        investigation_graph=build_default_investigation_graph(
            settings, event_observer=journal.observe if journal else None
        ),
        synthesizer=NoReviewerSynthesizer(
            StructuredNoReviewerModel(client, timeout_seconds=provider_timeout_seconds)
        ),
        checkpointer=saver,
    )
    try:
        result = MultiAgentRunner(
            graph=graph,
            traces=PostgresTraceRepository(settings, approach="no_reviewer"),
            model_name=FORMAL_MODEL,
            prompt_version=NO_REVIEWER_PROMPT_VERSION,
            budget=budget,
        ).run(case.investigation.investigation_id, thread_id=thread_id, run_id=run_id)
        raw_synthesis = NoReviewerSynthesis.model_validate(result.state["raw_synthesis"])
        raw = _raw_report(case, raw_synthesis)
        pre = raw.model_copy(deep=True)
        final = DiagnosisReport.model_validate(result.state["report"])
        role_events = result.state.get("evidence_role_audit", [])
        governance_events = list(role_events)
        if result.state.get("approval_policy_audit"):
            governance_events.append(
                {
                    "type": "approval_policy",
                    **result.state["approval_policy_audit"],
                }
            )
        raw_roles = report_role_assignments(raw)
        final_roles = report_role_assignments(final, role_corrections=role_events)
        selected = [SourceType(value) for value in result.state["routed_sources"]]
        available_ids = {item["evidence_id"] for item in result.state["evidence"]}
        usage_rows = result.state.get("model_usage", {}).values()
        return Holdout2RunRecord(
            run_id=run_id,
            case_id=case.case_id,
            repetition=repetition,
            approach="no_reviewer",
            status="completed",
            model_call_count=sum(int(item.get("attempt_count", 1)) for item in usage_rows),
            professional_agent_call_count=len(selected),
            tool_call_count=len(selected),
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            estimated_cost_usd=str(result.estimated_cost_usd),
            latency_ms=result.latency_ms,
            selected_sources=selected,
            available_evidence_ids=sorted(available_ids),
            raw_model_output=raw,
            raw_structured_output=raw_synthesis.model_dump(mode="json"),
            pre_governance_output=pre,
            governed_final_output=final,
            raw_role_assignments=raw_roles,
            governed_role_assignments=final_roles,
            governance_events=governance_events,
            stage_scores=_scores(
                case,
                raw=raw,
                pre=pre,
                final=final,
                selected_sources=selected,
                available_ids=available_ids,
                raw_roles=raw_roles,
                final_roles=final_roles,
                raw_hitl_assessable=False,
            ),
        )
    finally:
        saver.delete_thread(thread_id)


def _engineering_failure(case, approach, repetition, run_id, error, latency_ms):
    return Holdout2RunRecord(
        run_id=run_id,
        case_id=case.case_id,
        repetition=repetition,
        approach=approach,
        status="engineering_failed",
        model_call_count=0,
        professional_agent_call_count=0,
        tool_call_count=0,
        input_tokens=0,
        output_tokens=0,
        estimated_cost_usd="0",
        latency_ms=latency_ms,
        selected_sources=[],
        available_evidence_ids=[],
        raw_model_output=None,
        pre_governance_output=None,
        governed_final_output=None,
        raw_role_assignments={},
        governed_role_assignments={},
        governance_events=[],
        stage_scores=[
            score_holdout2_stage(
                case,
                stage=stage,
                report=None,
                selected_sources=[],
                available_evidence_ids=set(),
                role_assignments={},
                hitl_assessable=approach == "single_agent"
                or stage == GovernanceStage.governed_final,
            )
            for stage in GovernanceStage
        ],
        error_type=type(error).__name__,
        error_message=str(error)[:1000],
    )


def _attach_journal(record, case, journal):
    record = record.model_copy(update=journal.stats())
    if record.raw_structured_output is None:
        for response in reversed(record.provider_outputs):
            if response["schema"] not in {"DiagnosisReport", "NoReviewerSynthesis"}:
                continue
            try:
                parsed = json.loads(response["raw_output"])
                if not isinstance(parsed, dict):
                    break
                record.raw_structured_output = parsed
                raw = (
                    DiagnosisReport.model_validate(parsed)
                    if record.approach == "single_agent"
                    else _raw_report(case, NoReviewerSynthesis.model_validate(parsed))
                )
            except (ValueError, TypeError):
                break  # Invalid JSON still survives verbatim in provider_outputs.
            record.raw_model_output = raw
            record.pre_governance_output = raw.model_copy(deep=True)
            record.raw_role_assignments = report_role_assignments(raw)
            record.stage_scores = _scores(
                case,
                raw=raw,
                pre=raw,
                final=None,
                selected_sources=record.selected_sources,
                available_ids=set(record.available_evidence_ids),
                raw_roles=record.raw_role_assignments,
                final_roles={},
                raw_hitl_assessable=record.approach == "single_agent",
            )
            break
    return record


def main() -> int:
    args = parse_args()
    manifest = load_holdout2_manifest(MANIFEST_PATH)
    if not args.execute:
        plan = build_holdout2_plan(manifest)
        print(json.dumps({**plan.model_dump(), "frozen_assets_verified": False}, indent=2))
        raise SystemExit("Dry run only: refusing paid calls without --execute")
    if not args.authorization_reference:
        raise SystemExit("Paid execution requires --authorization-reference")

    build_holdout2_preflight(manifest)
    settings = Settings.from_env()
    assert_holdout2_database_ready(settings, manifest)
    settings.validate_model_configuration(manifest.model_name)
    approach_cap = validate_authorized_cost(
        args.approach_max_cost_usd, settings.productpulse_max_cost_usd
    )
    total_cap = Decimal(args.total_max_cost_usd)
    initial_approach = Decimal(args.initial_approach_spent_usd)
    initial_total = Decimal(args.initial_total_spent_usd)
    if min(approach_cap, total_cap) <= 0:
        raise SystemExit("Paid caps must be positive")
    if not (Decimal("0") <= initial_approach <= approach_cap):
        raise SystemExit("initial approach spend exceeds its hard cap")
    if not (Decimal("0") <= initial_total <= total_cap):
        raise SystemExit("initial total spend exceeds its hard cap")
    remaining = min(approach_cap - initial_approach, total_cap - initial_total)
    if remaining <= 0:
        raise SystemExit("No authorized budget remains")

    # This is intentionally the first paid-client construction point. All file,
    # leakage, authorization, database, Snapshot, and amount guards have passed.
    guard = SessionCostGuard(remaining)
    budget = frozen_run_budget(manifest)
    output_dir = args.output_dir / args.approach / _timestamp()
    output_dir.mkdir(parents=True, exist_ok=False)
    outcomes: list[dict] = []
    records: list[Holdout2RunRecord] = []
    schedule = [
        {"case_id": case.case_id, "repetition": repetition, "approach": args.approach}
        for repetition in range(1, manifest.repetitions_per_case + 1)
        for case in manifest.cases
    ]
    (output_dir / "schedule.json").write_text(
        json.dumps(schedule, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with postgres_checkpointer(settings) as saver:
        for repetition in range(1, manifest.repetitions_per_case + 1):
            for case in manifest.cases:
                started = time.monotonic()
                run_id = (
                    f"holdout2:{args.approach}:{case.case_id.lower()}:r{repetition}:{_timestamp()}"
                )
                journal = RunJournal(
                    output_dir / f"{case.case_id}-r{repetition}-attempts.jsonl",
                    run_id,
                    max_steps=budget.max_steps,
                )
                raw_client = None
                try:
                    raw_client, client = make_run_client(
                        settings,
                        manifest,
                        guard,
                        journal,
                        deadline=started + budget.timeout_seconds,
                    )
                    record = (
                        _run_single(
                            settings,
                            client,
                            budget,
                            case,
                            repetition,
                            run_id=run_id,
                            journal=journal,
                            provider_timeout_seconds=manifest.budget.provider_timeout_seconds,
                        )
                        if args.approach == "single_agent"
                        else _run_no_reviewer(
                            settings,
                            client,
                            budget,
                            case,
                            repetition,
                            saver,
                            run_id=run_id,
                            journal=journal,
                            provider_timeout_seconds=manifest.budget.provider_timeout_seconds,
                        )
                    )
                except AuditPersistenceError:
                    raise  # Do not dispatch further requests without durable accounting.
                except Exception as error:
                    record = _engineering_failure(
                        case,
                        args.approach,
                        repetition,
                        run_id,
                        error,
                        max(0, int((time.monotonic() - started) * 1000)),
                    )
                finally:
                    if raw_client is not None:
                        raw_client.close()
                record = _attach_journal(record, case, journal)
                records.append(record)
                path = output_dir / f"{case.case_id}-r{repetition}.json"
                path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
                outcomes.append(
                    {
                        "case_id": case.case_id,
                        "repetition": repetition,
                        "status": record.status,
                        "model_call_count": record.model_call_count,
                        "cost_usd": record.estimated_cost_usd,
                        "budget_accounted_cost_usd": record.budget_accounted_cost_usd,
                        "usage_unknown_attempts": record.usage_unknown_attempts,
                    }
                )

    batch = {
        "suite_id": manifest.suite_id,
        "suite_version": manifest.suite_version,
        "approach": args.approach,
        "authorization_reference": args.authorization_reference,
        "approach_max_cost_usd": str(approach_cap),
        "total_max_cost_usd": str(total_cap),
        "initial_approach_spent_usd": str(initial_approach),
        "initial_total_spent_usd": str(initial_total),
        "batch_spent_usd": str(sum(Decimal(row.estimated_cost_usd) for row in records)),
        "batch_budget_accounted_usd": str(guard.spent_usd),
        "usage_unknown_attempts": sum(row.usage_unknown_attempts for row in records),
        "actual_model_calls": sum(item.model_call_count for item in records),
        "professional_agent_calls": sum(item.professional_agent_call_count for item in records),
        "approach_summary": [
            item.model_dump(mode="json")
            for item in summarize_holdout2_records(records, manifest.cases)
        ],
        "engineering_failure_count": sum(
            item["status"] == "engineering_failed" for item in outcomes
        ),
        "engineering_failure_rate": sum(item["status"] == "engineering_failed" for item in outcomes)
        / len(outcomes),
        "outcomes": outcomes,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(batch, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(batch, ensure_ascii=False))
    return 0 if all(item["status"] != "engineering_failed" for item in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
