from __future__ import annotations

from typing import List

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
    ) -> None:
        self._tools = {
            SourceType.behavior: behavior,
            SourceType.feedback: feedback,
            SourceType.change: change,
        }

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
        return tool.investigate(investigation_id)
