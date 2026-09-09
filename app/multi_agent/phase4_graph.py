from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Protocol

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.models.diagnosis import DiagnosisReport
from app.models.evidence import EvidenceEnvelope
from app.models.investigation import InvestigationTask
from app.multi_agent.contracts import InvestigationGraphState
from app.multi_agent.planner import ExperimentPlanner
from app.multi_agent.review import EvidenceReviewer, FollowUpRequest, ReviewDraft
from app.multi_agent.workflow import WorkflowWriter

FOLLOW_UP_ROUTING_POLICY_VERSION = "follow-up-routing-v0.1"


class FollowUpExecutor(Protocol):
    def execute(
        self,
        task: InvestigationTask,
        request: FollowUpRequest,
    ) -> List[EvidenceEnvelope]: ...


class Phase4GraphState(InvestigationGraphState, total=False):
    review: Dict[str, Any]
    report: Dict[str, Any]
    approval: Dict[str, Any]
    follow_up: Dict[str, Any]
    action_write: Dict[str, Any]
    review_round: int
    follow_up_attempts: int
    model_usage: Dict[str, Dict[str, Any]]


def build_review_and_hitl_graph(
    *,
    investigation_graph: Any,
    reviewer: EvidenceReviewer,
    planner: ExperimentPlanner,
    follow_up_executor: FollowUpExecutor,
    workflow_writer: WorkflowWriter,
    checkpointer: Any,
):
    if checkpointer is None:
        raise ValueError("Phase 4 HITL requires a checkpointer")

    def review_node(state: Phase4GraphState) -> Dict[str, Any]:
        started_at = datetime.now(timezone.utc)
        task = InvestigationTask.model_validate(state["task"])
        evidence = [EvidenceEnvelope.model_validate(item) for item in state["evidence"]]
        review_round = state.get("review_round", 0) + 1
        call = reviewer.review(task, evidence, review_round=review_round)
        completed_at = datetime.now(timezone.utc)
        result = call.value
        usage = call.usage
        model_usage = dict(state.get("model_usage", {}))
        model_usage[f"reviewer_round_{review_round}"] = {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "estimated_cost_usd": str(usage.estimated_cost_usd),
            "attempt_count": call.attempt_count,
            "started_at": started_at.isoformat(),
            "completed_at": completed_at.isoformat(),
            "latency_ms": max(
                0, int((completed_at - started_at).total_seconds() * 1000)
            ),
        }
        return {
            "review": result.model_dump(mode="json"),
            "review_round": review_round,
            "model_usage": model_usage,
        }

    def plan_node(state: Phase4GraphState) -> Dict[str, Any]:
        task = InvestigationTask.model_validate(state["task"])
        review = ReviewDraft.model_validate(state["review"])
        report = planner.plan(task, review)
        return {"report": report.model_dump(mode="json")}

    def after_plan(state: Phase4GraphState) -> str:
        report = DiagnosisReport.model_validate(state["report"])
        review = ReviewDraft.model_validate(state["review"])
        if review.follow_up_requests:
            return "follow_up" if state.get("follow_up_attempts", 0) == 0 else "done"
        return "approval" if report.requires_human_approval else "done"

    def follow_up_node(
        state: Phase4GraphState,
        config: RunnableConfig,
    ) -> Dict[str, Any]:
        task = InvestigationTask.model_validate(state["task"])
        review = ReviewDraft.model_validate(state["review"])
        request = review.follow_up_requests[0]
        result = workflow_writer.record_follow_up(
            task,
            request,
            thread_id=str(config["configurable"]["thread_id"]),
            attempt=1,
        )
        supplemental = follow_up_executor.execute(task, request)
        available = {
            item["evidence_id"]: item for item in state.get("evidence", [])
        }
        existing_ids = set(available)
        available.update(
            {item.evidence_id: item.model_dump(mode="json") for item in supplemental}
        )
        new_evidence_count = len(set(available) - existing_ids)
        workflow_writer.complete_follow_up(
            gap_id=result["gap_id"],
            follow_up_id=result["follow_up_id"],
        )
        return {
            "follow_up": {
                **result,
                "returned_evidence_count": len(supplemental),
                "new_evidence_count": new_evidence_count,
            },
            "follow_up_attempts": 1,
            "evidence": list(available.values()),
        }

    def after_follow_up(state: Phase4GraphState) -> str:
        follow_up = state.get("follow_up", {})
        if int(follow_up.get("new_evidence_count", 0)) > 0:
            return "review"
        report = DiagnosisReport.model_validate(state["report"])
        return "approval" if report.requires_human_approval else "done"

    def approval_node(
        state: Phase4GraphState,
        config: RunnableConfig,
    ) -> Dict[str, Any]:
        task = InvestigationTask.model_validate(state["task"])
        report = DiagnosisReport.model_validate(state["report"])
        decision = interrupt(
            {
                "type": "approval_required",
                "investigation_id": report.investigation_id,
                "preview": report.model_dump(mode="json"),
            }
        )
        if not isinstance(decision, dict) or not isinstance(decision.get("approved"), bool):
            raise ValueError("Approval resume value must contain boolean approved")
        reason = str(decision.get("reason", ""))[:500]
        thread_id = str(config["configurable"]["thread_id"])
        write_result = workflow_writer.record_decision(
            thread_id=thread_id,
            task=task,
            report=report,
            approved=decision["approved"],
            reason=reason,
        )
        return {
            "approval": {
                "approved": decision["approved"],
                "reason": reason,
            },
            "action_write": write_result,
        }

    builder = StateGraph(Phase4GraphState)
    builder.add_node("investigate", investigation_graph)
    builder.add_node("review", review_node)
    builder.add_node("plan", plan_node)
    builder.add_node("follow_up", follow_up_node)
    builder.add_node("approval", approval_node)
    builder.add_edge(START, "investigate")
    builder.add_edge("investigate", "review")
    builder.add_edge("review", "plan")
    builder.add_conditional_edges(
        "plan",
        after_plan,
        {"approval": "approval", "follow_up": "follow_up", "done": END},
    )
    builder.add_conditional_edges(
        "follow_up",
        after_follow_up,
        {"review": "review", "approval": "approval", "done": END},
    )
    builder.add_edge("approval", END)
    return builder.compile(checkpointer=checkpointer)
