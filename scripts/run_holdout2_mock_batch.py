from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from app.config import Settings
from app.evaluation.holdout2 import load_holdout2_manifest
from app.evaluation.holdout2_mock import build_visible_evidence_mock_report
from app.evaluation.holdout2_scoring import (
    GovernanceStage,
    Holdout2RunRecord,
    report_role_assignments,
    score_holdout2_stage,
    summarize_holdout2_records,
)
from app.evidence_roles import normalize_supporting_evidence_roles
from app.models.evidence import SourceType
from app.multi_agent.approval_policy import decide_approval, experiment_draft_is_complete
from app.multi_agent.coordinator import CoordinatorPolicy
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.investigation import InvestigationRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool

MANIFEST = Path("evaluation/suites/holdout-v0.2.json")
OUTPUT = Path("artifacts/evaluation/holdout-v0.2/readiness-repaired/mock-preflight.jsonl")
SUMMARY = Path("artifacts/evaluation/holdout-v0.2/readiness-repaired/mock-preflight-summary.json")


def main() -> int:
    manifest = load_holdout2_manifest(MANIFEST)
    settings = Settings.from_env()
    investigations = InvestigationRepository(settings)
    tools = {
        SourceType.behavior: BehaviorTool(BehaviorRepository(settings)),
        SourceType.feedback: FeedbackTool(FeedbackRepository(settings)),
        SourceType.change: ChangeTool(ChangeRepository(settings)),
    }
    records: list[Holdout2RunRecord] = []
    # The Runtime loop receives only stable IDs. Golden truth is consulted only
    # afterward by the evaluator call below.
    cases_by_id = {case.case_id: case for case in manifest.cases}
    schedule = [
        (case.case_id, approach, repetition)
        for repetition in range(1, manifest.repetitions_per_case + 1)
        for approach in manifest.approaches
        for case in manifest.cases
    ]
    for case_id, approach, repetition in schedule:
        started = time.monotonic()
        case = cases_by_id[case_id]
        task = investigations.get(case.investigation.investigation_id)
        route = CoordinatorPolicy().route(task)
        evidence = [
            item
            for source in route.sources
            for item in tools[source].investigate(task.investigation_id)
        ]
        raw = build_visible_evidence_mock_report(task, evidence)
        raw_roles = report_role_assignments(raw)
        final = raw
        final_roles = dict(raw_roles)
        governance_events: list[dict] = []
        status = "completed"
        error_type = None
        error_message = None
        if approach == "single_agent":
            _, corrections = normalize_supporting_evidence_roles(
                raw.hypotheses, evidence, raw.affected_scope
            )
            if corrections:
                final = None
                final_roles = {}
                status = "governance_rejected"
                error_type = "SingleAgentGovernanceError"
                error_message = "counter evidence cited as positive support"
                governance_events = [item.model_dump(mode="json") for item in corrections]
        else:
            normalized_hypotheses, corrections = normalize_supporting_evidence_roles(
                raw.hypotheses, evidence, raw.affected_scope
            )
            policy = decide_approval(
                task.requested_action,
                action_ready=raw.requires_human_approval,
                has_blocking_gap=False,
                draft_complete=experiment_draft_is_complete(
                    target_scope=raw.validation_plan.target_scope,
                    primary_metrics=raw.validation_plan.primary_metrics,
                    guardrail_metrics=raw.validation_plan.guardrail_metrics,
                    risks=raw.validation_plan.risks,
                    stop_conditions=raw.validation_plan.stop_conditions,
                    rollback_conditions=raw.validation_plan.rollback_conditions,
                ),
            )
            final = raw.model_copy(
                update={
                    "hypotheses": normalized_hypotheses,
                    "requires_human_approval": policy.requires_human_approval,
                }
            )
            final_roles = report_role_assignments(
                final, role_corrections=[item.model_dump(mode="json") for item in corrections]
            )
            governance_events = [
                *[item.model_dump(mode="json") for item in corrections],
                {
                    "type": "approval_policy",
                    "policy_version": policy.policy_version,
                    "reason_code": policy.reason_code,
                },
            ]
        available_ids = {item.evidence_id for item in evidence}
        records.append(
            Holdout2RunRecord(
                run_id=f"holdout2-mock:{approach}:{case_id.lower()}:r{repetition}",
                case_id=case_id,
                repetition=repetition,
                approach=approach,
                status=status,
                model_call_count=0,
                professional_agent_call_count=(
                    len(route.sources) if approach == "no_reviewer" else 0
                ),
                tool_call_count=len(route.sources),
                input_tokens=0,
                output_tokens=0,
                estimated_cost_usd="0",
                latency_ms=max(0, int((time.monotonic() - started) * 1000)),
                selected_sources=route.sources,
                available_evidence_ids=sorted(available_ids),
                raw_model_output=raw,
                raw_structured_output=raw.model_dump(mode="json"),
                pre_governance_output=raw,
                governed_final_output=final,
                raw_role_assignments=raw_roles,
                governed_role_assignments=final_roles,
                governance_events=governance_events,
                stage_scores=[
                    score_holdout2_stage(
                        case,
                        stage=GovernanceStage.raw_model,
                        report=raw,
                        selected_sources=route.sources,
                        available_evidence_ids=available_ids,
                        role_assignments=raw_roles,
                    ),
                    score_holdout2_stage(
                        case,
                        stage=GovernanceStage.pre_governance,
                        report=raw,
                        selected_sources=route.sources,
                        available_evidence_ids=available_ids,
                        role_assignments=raw_roles,
                    ),
                    score_holdout2_stage(
                        case,
                        stage=GovernanceStage.governed_final,
                        report=final,
                        selected_sources=route.sources,
                        available_evidence_ids=available_ids,
                        role_assignments=final_roles,
                    ),
                ],
                error_type=error_type,
                error_message=error_message,
            )
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        "".join(record.model_dump_json() + "\n" for record in records),
        encoding="utf-8",
    )
    status_counts = Counter((record.approach, record.status) for record in records)
    summary = {
        "suite_id": manifest.suite_id,
        "purpose": "structural Mock only; not a model-quality result",
        "workflow_case_runs": len(records),
        "actual_model_calls": sum(record.model_call_count for record in records),
        "professional_agent_calls": sum(record.professional_agent_call_count for record in records),
        "tool_calls": sum(record.tool_call_count for record in records),
        "status_counts": {
            f"{approach}:{status}": count
            for (approach, status), count in sorted(status_counts.items())
        },
        "paid_cost_usd": "0",
        "approach_summaries": [
            item.model_dump(mode="json")
            for item in summarize_holdout2_records(records, manifest.cases)
        ],
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
