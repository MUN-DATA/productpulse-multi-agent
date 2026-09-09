from __future__ import annotations

from datetime import datetime, timezone
from threading import Barrier
from typing import Dict, List

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.models.evidence import EvidenceEnvelope, EvidenceKind, SourceType
from app.models.investigation import InvestigationTask, RequestedAction
from app.multi_agent.agents import (
    SpecialistAgent,
    make_behavior_agent,
    make_change_agent,
    make_feedback_agent,
)
from app.multi_agent.coordinator import CoordinatorPolicy
from app.multi_agent.graph import build_investigation_graph

UTC = timezone.utc


def task(
    *,
    investigation_id: str = "PP-G-001",
    query: str = "Investigate the checkout drop after release",
    release_hint: str | None = "ios-4.2",
    action: RequestedAction = RequestedAction.draft_issue,
) -> InvestigationTask:
    return InvestigationTask(
        investigation_id=investigation_id,
        query=query,
        metric_key="checkout_conversion",
        observation_start=datetime(2026, 8, 2, tzinfo=UTC),
        observation_end=datetime(2026, 8, 3, tzinfo=UTC),
        comparison_start=datetime(2026, 7, 30, tzinfo=UTC),
        comparison_end=datetime(2026, 8, 1, tzinfo=UTC),
        requested_scope={"platforms": ["ios"]},
        release_hint=release_hint,
        requested_action=action,
        data_snapshot_version="snapshot-v1",
    )


class FakeRepository:
    def __init__(self, tasks: Dict[str, InvestigationTask]) -> None:
        self.tasks = tasks

    def get(self, investigation_id: str) -> InvestigationTask:
        return self.tasks[investigation_id]


class FakeTool:
    def __init__(
        self,
        source: SourceType,
        *,
        barrier: Barrier | None = None,
        error: Exception | None = None,
    ) -> None:
        self.source = source
        self.barrier = barrier
        self.error = error

    def investigate(self, investigation_id: str) -> List[EvidenceEnvelope]:
        if self.barrier is not None:
            self.barrier.wait(timeout=2)
        if self.error is not None:
            raise self.error
        kinds = {
            SourceType.behavior: EvidenceKind.aggregate,
            SourceType.feedback: EvidenceKind.user_report,
            SourceType.change: EvidenceKind.change_record,
        }
        now = datetime(2026, 8, 3, tzinfo=UTC)
        return [
            EvidenceEnvelope(
                evidence_id=f"{self.source.value}-1",
                source_type=self.source,
                source_record_ids=[f"raw-{self.source.value}-1"],
                observed_start=now,
                observed_end=now,
                collected_at=now,
                scope={"platforms": ["ios"]},
                summary=f"{self.source.value} synthetic evidence",
                evidence_kind=kinds[self.source],
                provenance={"data_snapshot_version": "snapshot-v1"},
                limitations=["synthetic data"],
            )
        ]


def agents(
    *,
    barrier: Barrier | None = None,
    behavior_error: Exception | None = None,
    feedback_error: Exception | None = None,
    change_error: Exception | None = None,
) -> Dict[SourceType, SpecialistAgent]:
    return {
        SourceType.behavior: make_behavior_agent(
            FakeTool(SourceType.behavior, barrier=barrier, error=behavior_error)
        ),
        SourceType.feedback: make_feedback_agent(
            FakeTool(SourceType.feedback, barrier=barrier, error=feedback_error)
        ),
        SourceType.change: make_change_agent(
            FakeTool(SourceType.change, barrier=barrier, error=change_error)
        ),
    }


def graph_for(item: InvestigationTask, specialist_agents=None, checkpointer=None):
    return build_investigation_graph(
        repository=FakeRepository({item.investigation_id: item}),
        coordinator=CoordinatorPolicy(),
        agents=specialist_agents or agents(),
        checkpointer=checkpointer,
    )


def test_coordinator_routes_only_needed_sources() -> None:
    policy = CoordinatorPolicy()
    measurement_case = task(
        investigation_id="PP-G-003",
        query="Diagnose a possible measurement anomaly after version change",
        action=RequestedAction.diagnose_only,
    )
    insufficient_case = task(
        investigation_id="PP-G-005",
        query="Investigate sparse checkout evidence",
        action=RequestedAction.draft_experiment,
    )
    behavior_only = task(
        query="Diagnose the conversion anomaly",
        release_hint=None,
        action=RequestedAction.diagnose_only,
    )

    assert policy.route(measurement_case).sources == [SourceType.behavior, SourceType.change]
    assert policy.route(insufficient_case).sources == list(SourceType)
    assert policy.route(behavior_only).sources == [SourceType.behavior]


def test_graph_runs_three_specialists_in_parallel_and_fans_in() -> None:
    barrier = Barrier(3)
    item = task()
    graph = graph_for(item, agents(barrier=barrier))

    result = graph.invoke({"investigation_id": item.investigation_id})

    assert result["status"] == "completed"
    assert result["routed_sources"] == ["behavior", "feedback", "change"]
    assert {item["source_type"] for item in result["evidence"]} == {
        "behavior",
        "feedback",
        "change",
    }
    assert result["failures"] == []


def test_specialist_receives_only_its_minimum_context() -> None:
    item = task()
    result = graph_for(item).invoke({"investigation_id": item.investigation_id})
    contexts = {
        branch["source_type"]: set(branch["context_fields"])
        for branch in result["branch_results"].values()
    }

    assert "metric_key" in contexts["behavior"]
    assert "query" not in contexts["behavior"]
    assert "query" in contexts["feedback"]
    assert "metric_key" not in contexts["feedback"]
    assert "release_hint" in contexts["change"]
    assert "requested_action" not in set().union(*contexts.values())


def test_one_branch_failure_preserves_other_evidence() -> None:
    item = task()
    result = graph_for(
        item,
        agents(feedback_error=TimeoutError("synthetic feedback timeout")),
    ).invoke({"investigation_id": item.investigation_id})

    assert result["status"] == "partial"
    assert {item["source_type"] for item in result["evidence"]} == {
        "behavior",
        "change",
    }
    assert result["failures"] == [
        {
            "agent_name": "feedback_analyst",
            "source_type": "feedback",
            "error_type": "TimeoutError",
            "error_message": "synthetic feedback timeout",
        }
    ]


@pytest.mark.parametrize(
    ("failed_source", "agent_name"),
    [
        (SourceType.behavior, "behavior_analyst"),
        (SourceType.feedback, "feedback_analyst"),
        (SourceType.change, "change_analyst"),
    ],
)
def test_each_source_failure_is_isolated(
    failed_source: SourceType,
    agent_name: str,
) -> None:
    item = task()
    error = TimeoutError(f"synthetic {failed_source.value} timeout")
    kwargs = {f"{failed_source.value}_error": error}

    result = graph_for(item, agents(**kwargs)).invoke(
        {"investigation_id": item.investigation_id}
    )

    assert result["status"] == "partial"
    assert {entry["source_type"] for entry in result["evidence"]} == (
        {source.value for source in SourceType} - {failed_source.value}
    )
    assert result["failures"] == [
        {
            "agent_name": agent_name,
            "source_type": failed_source.value,
            "error_type": "TimeoutError",
            "error_message": str(error),
        }
    ]


def test_in_memory_checkpoint_records_graph_state() -> None:
    item = task(investigation_id="PP-G-003", action=RequestedAction.diagnose_only)
    saver = InMemorySaver()
    graph = graph_for(item, checkpointer=saver)
    config = {"configurable": {"thread_id": "phase3-unit-pp-g-003"}}

    result = graph.invoke({"investigation_id": item.investigation_id}, config=config)
    snapshot = graph.get_state(config)

    assert result["status"] == "completed"
    assert snapshot.values["investigation_id"] == "PP-G-003"
    assert snapshot.values["status"] == "completed"


def test_checkpoint_replay_replaces_each_source_instead_of_duplicating() -> None:
    item = task()
    saver = InMemorySaver()
    graph = graph_for(item, checkpointer=saver)
    config = {"configurable": {"thread_id": "phase3-unit-replay"}}

    first = graph.invoke({"investigation_id": item.investigation_id}, config=config)
    second = graph.invoke({"investigation_id": item.investigation_id}, config=config)

    assert len(first["branch_results"]) == 3
    assert len(second["branch_results"]) == 3
    assert len(first["evidence"]) == 3
    assert len(second["evidence"]) == 3
