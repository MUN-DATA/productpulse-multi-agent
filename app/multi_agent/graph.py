from __future__ import annotations

from typing import Any, Callable, Dict, List

from langgraph.graph import END, START, StateGraph

from app.models.evidence import SourceType
from app.models.investigation import InvestigationTask
from app.multi_agent.agents import SpecialistAgent
from app.multi_agent.contracts import (
    BranchStatus,
    GraphStatus,
    InvestigationGraphState,
    SpecialistContext,
    SpecialistResult,
)
from app.multi_agent.coordinator import CoordinatorPolicy
from app.repositories.investigation import InvestigationRepository


def _context_for(source: SourceType, task: InvestigationTask) -> SpecialistContext:
    shared = {
        "observation_start": task.observation_start.isoformat(),
        "observation_end": task.observation_end.isoformat(),
        "comparison_start": task.comparison_start.isoformat(),
        "comparison_end": task.comparison_end.isoformat(),
        "requested_scope": task.requested_scope,
    }
    if source == SourceType.behavior:
        fields = {**shared, "metric_key": task.metric_key}
    elif source == SourceType.feedback:
        fields = {**shared, "query": task.query}
    else:
        fields = {**shared, "release_hint": task.release_hint}
    return SpecialistContext(
        investigation_id=task.investigation_id,
        data_snapshot_version=task.data_snapshot_version,
        context_fields=fields,
    )


def build_investigation_graph(
    *,
    repository: InvestigationRepository,
    coordinator: CoordinatorPolicy,
    agents: Dict[SourceType, SpecialistAgent],
    checkpointer: Any | None = None,
    event_observer: Callable[[dict], None] | None = None,
):
    missing = set(SourceType) - set(agents)
    if missing:
        raise ValueError(f"Missing specialist agents: {sorted(item.value for item in missing)}")

    def coordinate(state: InvestigationGraphState) -> Dict[str, Any]:
        task = repository.get(state["investigation_id"])
        decision = coordinator.route(task)
        return {
            "task": task.model_dump(mode="json"),
            "routed_sources": [source.value for source in decision.sources],
            "routing_reasons": {
                source.value: reason for source, reason in decision.reasons.items()
            },
        }

    def routes(state: InvestigationGraphState) -> List[str]:
        return list(state["routed_sources"])

    def branch_node(source: SourceType) -> Callable[[InvestigationGraphState], Dict[str, Any]]:
        def investigate(state: InvestigationGraphState) -> Dict[str, Any]:
            task = InvestigationTask.model_validate(state["task"])
            if event_observer:
                event_observer({"kind": "specialist", "status": "started", "source": source.value})
            result = agents[source].run(_context_for(source, task))
            if event_observer:
                event_observer(
                    {
                        "kind": "specialist",
                        "status": result.status.value,
                        "source": source.value,
                        "error_type": result.error_type,
                        "evidence_ids": [item.evidence_id for item in result.evidence],
                    }
                )
            return {"branch_results": {source.value: result.model_dump(mode="json")}}

        return investigate

    def aggregate(state: InvestigationGraphState) -> Dict[str, Any]:
        results = [
            SpecialistResult.model_validate(item) for item in state["branch_results"].values()
        ]
        results.sort(key=lambda item: list(SourceType).index(item.source_type))
        completed = [item for item in results if item.status == BranchStatus.completed]
        failed = [item for item in results if item.status == BranchStatus.failed]
        if completed and failed:
            status = GraphStatus.partial
        elif completed:
            status = GraphStatus.completed
        else:
            status = GraphStatus.failed
        evidence = [item for result in completed for item in result.evidence]
        return {
            "evidence": [item.model_dump(mode="json") for item in evidence],
            "failures": [
                {
                    "agent_name": item.agent_name,
                    "source_type": item.source_type.value,
                    "error_type": item.error_type,
                    "error_message": item.error_message,
                }
                for item in failed
            ],
            "status": status.value,
        }

    builder = StateGraph(InvestigationGraphState)
    builder.add_node("coordinator", coordinate)
    for source in SourceType:
        builder.add_node(source.value, branch_node(source))
    builder.add_node("aggregate", aggregate, defer=True)
    builder.add_edge(START, "coordinator")
    builder.add_conditional_edges(
        "coordinator",
        routes,
        {source.value: source.value for source in SourceType},
    )
    for source in SourceType:
        builder.add_edge(source.value, "aggregate")
    builder.add_edge("aggregate", END)
    return builder.compile(checkpointer=checkpointer)
