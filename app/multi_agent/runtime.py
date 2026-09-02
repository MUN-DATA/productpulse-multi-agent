from __future__ import annotations

from typing import Any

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


def build_default_investigation_graph(
    settings: Settings,
    *,
    checkpointer: Any | None = None,
):
    """Wire the Phase 3 graph with least-privilege, source-specific tools."""

    agents = {
        SourceType.behavior: make_behavior_agent(
            BehaviorTool(BehaviorRepository(settings))
        ),
        SourceType.feedback: make_feedback_agent(
            FeedbackTool(FeedbackRepository(settings))
        ),
        SourceType.change: make_change_agent(ChangeTool(ChangeRepository(settings))),
    }
    return build_investigation_graph(
        repository=InvestigationRepository(settings),
        coordinator=CoordinatorPolicy(),
        agents=agents,
        checkpointer=checkpointer,
    )
