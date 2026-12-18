from __future__ import annotations

from typing import Callable, List

from app.models.evidence import EvidenceEnvelope, SourceType
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool


class ToolRegistry:
    def __init__(
        self,
        behavior: BehaviorTool,
        feedback: FeedbackTool,
        change: ChangeTool,
        event_observer: Callable[[dict], None] | None = None,
    ) -> None:
        self._tools = {
            SourceType.behavior: behavior,
            SourceType.feedback: feedback,
            SourceType.change: change,
        }
        self._observer = event_observer

    @property
    def available_sources(self) -> List[SourceType]:
        return list(self._tools)

    def execute(
        self,
        source: SourceType,
        investigation_id: str,
    ) -> List[EvidenceEnvelope]:
        tool = self._tools.get(source)
        if tool is None:
            raise ValueError(f"Unsupported source: {source}")
        if self._observer:
            self._observer({"kind": "tool", "status": "started", "source": source.value})
        evidence = tool.investigate(investigation_id)
        if self._observer:
            self._observer(
                {
                    "kind": "tool",
                    "status": "completed",
                    "source": source.value,
                    "evidence_ids": [item.evidence_id for item in evidence],
                }
            )
        return evidence
