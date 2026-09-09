from __future__ import annotations

from typing import Any, Dict, List, Protocol, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.models.investigation import InvestigationTask
from app.multi_agent.workflow import WorkflowWriter
from app.opportunity.scoring import (
    OpportunityAssessment,
    OpportunityCandidateInput,
    build_opportunity_assessment,
)
from app.repositories.investigation import InvestigationRepository


class SignalBuilder(Protocol):
    def build(self, investigation_id: str) -> List[OpportunityCandidateInput]: ...


class OpportunityWorkflowState(TypedDict, total=False):
    investigation_id: str
    task: Dict[str, Any]
    candidates: List[Dict[str, Any]]
    assessment: Dict[str, Any]
    approval: Dict[str, Any]
    action_write: Dict[str, Any]


def build_opportunity_workflow(
    *,
    repository: InvestigationRepository,
    signal_builder: SignalBuilder,
    workflow_writer: WorkflowWriter,
    checkpointer: Any,
):
    if checkpointer is None:
        raise ValueError("Opportunity approval workflow requires a checkpointer")

    def load_signals(state: OpportunityWorkflowState) -> Dict[str, Any]:
        task = repository.get(state["investigation_id"])
        candidates = signal_builder.build(task.investigation_id)
        return {
            "task": task.model_dump(mode="json"),
            "candidates": [item.model_dump(mode="json") for item in candidates],
        }

    def score(state: OpportunityWorkflowState) -> Dict[str, Any]:
        task = InvestigationTask.model_validate(state["task"])
        candidates = [
            OpportunityCandidateInput.model_validate(item) for item in state["candidates"]
        ]
        assessment = build_opportunity_assessment(task, candidates)
        return {"assessment": assessment.model_dump(mode="json")}

    def after_score(state: OpportunityWorkflowState) -> str:
        assessment = OpportunityAssessment.model_validate(state["assessment"])
        return "approval" if assessment.requires_human_approval else "done"

    def approve(
        state: OpportunityWorkflowState,
        config: RunnableConfig,
    ) -> Dict[str, Any]:
        task = InvestigationTask.model_validate(state["task"])
        assessment = OpportunityAssessment.model_validate(state["assessment"])
        decision = interrupt(
            {
                "type": "approval_required",
                "investigation_id": assessment.investigation_id,
                "artifact_type": "mock_opportunity",
                "preview": assessment.model_dump(mode="json"),
            }
        )
        if not isinstance(decision, dict) or not isinstance(decision.get("approved"), bool):
            raise ValueError("Approval resume value must contain boolean approved")
        reason = str(decision.get("reason", ""))[:500]
        write = workflow_writer.record_decision(
            thread_id=str(config["configurable"]["thread_id"]),
            task=task,
            report=assessment,
            approved=decision["approved"],
            reason=reason,
        )
        return {
            "approval": {"approved": decision["approved"], "reason": reason},
            "action_write": write,
        }

    builder = StateGraph(OpportunityWorkflowState)
    builder.add_node("load_signals", load_signals)
    builder.add_node("score", score)
    builder.add_node("approval", approve)
    builder.add_edge(START, "load_signals")
    builder.add_edge("load_signals", "score")
    builder.add_conditional_edges(
        "score", after_score, {"approval": "approval", "done": END}
    )
    builder.add_edge("approval", END)
    return builder.compile(checkpointer=checkpointer)
