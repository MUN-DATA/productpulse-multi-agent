from __future__ import annotations

from typing import Any, Dict, Protocol, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.models.investigation import InvestigationTask
from app.multi_agent.workflow import WorkflowWriter
from app.release_risk.assessment import ReleaseRiskAssessment, ReleaseRiskInput, assess_release_risk
from app.repositories.investigation import InvestigationRepository


class SignalBuilder(Protocol):
    def build(self, investigation_id: str) -> ReleaseRiskInput: ...


class ReleaseRiskWorkflowState(TypedDict, total=False):
    investigation_id: str
    task: Dict[str, Any]
    release: Dict[str, Any]
    assessment: Dict[str, Any]
    approval: Dict[str, Any]
    action_write: Dict[str, Any]


def build_release_risk_workflow(
    *,
    repository: InvestigationRepository,
    signal_builder: SignalBuilder,
    workflow_writer: WorkflowWriter,
    checkpointer: Any,
):
    if checkpointer is None:
        raise ValueError("Release-risk approval workflow requires a checkpointer")

    def load(state: ReleaseRiskWorkflowState) -> Dict[str, Any]:
        task = repository.get(state["investigation_id"])
        release = signal_builder.build(task.investigation_id)
        return {
            "task": task.model_dump(mode="json"),
            "release": release.model_dump(mode="json"),
        }

    def assess(state: ReleaseRiskWorkflowState) -> Dict[str, Any]:
        result = assess_release_risk(
            InvestigationTask.model_validate(state["task"]),
            ReleaseRiskInput.model_validate(state["release"]),
        )
        return {"assessment": result.model_dump(mode="json")}

    def route(state: ReleaseRiskWorkflowState) -> str:
        result = ReleaseRiskAssessment.model_validate(state["assessment"])
        return "approval" if result.requires_human_approval else "blocked"

    def approve(
        state: ReleaseRiskWorkflowState,
        config: RunnableConfig,
    ) -> Dict[str, Any]:
        task = InvestigationTask.model_validate(state["task"])
        result = ReleaseRiskAssessment.model_validate(state["assessment"])
        decision = interrupt(
            {
                "type": "approval_required",
                "investigation_id": result.investigation_id,
                "artifact_type": "mock_release_checklist",
                "preview": result.model_dump(mode="json"),
            }
        )
        if not isinstance(decision, dict) or not isinstance(decision.get("approved"), bool):
            raise ValueError("Approval resume value must contain boolean approved")
        reason = str(decision.get("reason", ""))[:500]
        write = workflow_writer.record_decision(
            thread_id=str(config["configurable"]["thread_id"]),
            task=task,
            report=result,
            approved=decision["approved"],
            reason=reason,
        )
        return {
            "approval": {"approved": decision["approved"], "reason": reason},
            "action_write": write,
        }

    builder = StateGraph(ReleaseRiskWorkflowState)
    builder.add_node("load", load)
    builder.add_node("assess", assess)
    builder.add_node("approval", approve)
    builder.add_edge(START, "load")
    builder.add_edge("load", "assess")
    builder.add_conditional_edges("assess", route, {"approval": "approval", "blocked": END})
    builder.add_edge("approval", END)
    return builder.compile(checkpointer=checkpointer)
