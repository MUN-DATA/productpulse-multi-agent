from __future__ import annotations

from typing import Any, Callable

from app.config import Settings
from app.models.evidence import SourceType
from app.multi_agent.agents import (
    make_behavior_agent,
    make_change_agent,
    make_feedback_agent,
)
from app.multi_agent.coordinator import CoordinatorPolicy
from app.multi_agent.graph import build_investigation_graph
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.investigation import InvestigationRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool


class NoAdditionalEvidenceFollowUpExecutor:
    """Represents an unavailable external follow-up source without inventing evidence."""

    def execute(self, task, request):
        return []


class _ObservedTool:
    def __init__(self, tool, source: SourceType, observer) -> None:
        self.tool, self.source, self.observer = tool, source, observer

    def investigate(self, investigation_id):
        self.observer({"kind": "tool", "status": "started", "source": self.source.value})
        evidence = self.tool.investigate(investigation_id)
        self.observer(
            {
                "kind": "tool",
                "status": "completed",
                "source": self.source.value,
                "evidence_ids": [item.evidence_id for item in evidence],
            }
        )
        return evidence


def build_default_investigation_graph(
    settings: Settings,
    *,
    checkpointer: Any | None = None,
    event_observer: Callable[[dict], None] | None = None,
):
    """Wire the Phase 3 graph with least-privilege, source-specific tools."""

    def observed(tool, source):
        return _ObservedTool(tool, source, event_observer) if event_observer else tool

    agents = {
        SourceType.behavior: make_behavior_agent(
            observed(BehaviorTool(BehaviorRepository(settings)), SourceType.behavior)
        ),
        SourceType.feedback: make_feedback_agent(
            observed(FeedbackTool(FeedbackRepository(settings)), SourceType.feedback)
        ),
        SourceType.change: make_change_agent(
            observed(ChangeTool(ChangeRepository(settings)), SourceType.change)
        ),
    }
    return build_investigation_graph(
        repository=InvestigationRepository(settings),
        coordinator=CoordinatorPolicy(),
        agents=agents,
        checkpointer=checkpointer,
        event_observer=event_observer,
    )
