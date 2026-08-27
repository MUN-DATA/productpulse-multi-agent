from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from app.baseline.contracts import ModelCallResult, ModelUsage
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import EvidenceEnvelope, SourceType
from app.models.investigation import InvestigationTask


@dataclass(frozen=True)
class ScriptedResponse:
    selected_sources: List[SourceType]
    report: DiagnosisReport
    selection_usage: ModelUsage = ModelUsage()
    diagnosis_usage: ModelUsage = ModelUsage()


class ScriptedSingleAgentModel:
    """Offline-only model double. It is never a quality baseline result."""

    def __init__(self, responses: Dict[str, ScriptedResponse]) -> None:
        self._responses = responses

    @property
    def model_name(self) -> str:
        return "scripted-offline-test-model"

    def select_tools(
        self,
        task: InvestigationTask,
        available_sources: List[SourceType],
    ) -> ModelCallResult[List[SourceType]]:
        response = self._responses[task.investigation_id]
        if any(source not in available_sources for source in response.selected_sources):
            raise ValueError("Script requested an unavailable source")
        return ModelCallResult(response.selected_sources, response.selection_usage)

    def diagnose(
        self,
        task: InvestigationTask,
        evidence: List[EvidenceEnvelope],
    ) -> ModelCallResult[DiagnosisReport]:
        return ModelCallResult(
            self._responses[task.investigation_id].report,
            self._responses[task.investigation_id].diagnosis_usage,
        )
