from __future__ import annotations

from typing import List, Protocol, Type, TypeVar

from pydantic import BaseModel, ConfigDict

from app.baseline.contracts import ModelCallResult, SingleAgentModel
from app.baseline.prompts import (
    ChatMessage,
    build_diagnosis_messages,
    build_tool_selection_messages,
)
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import EvidenceEnvelope, SourceType
from app.models.investigation import InvestigationTask

T = TypeVar("T", bound=BaseModel)


class ToolSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_sources: List[SourceType]


class StructuredCompletionClient(Protocol):
    @property
    def model_name(self) -> str:
        ...

    def complete(
        self,
        messages: List[ChatMessage],
        response_model: Type[T],
        timeout_seconds: float,
    ) -> ModelCallResult[T]:
        ...


class StructuredSingleAgentModel(SingleAgentModel):
    def __init__(
        self,
        client: StructuredCompletionClient,
        timeout_seconds: float = 30.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._client = client
        self._timeout_seconds = timeout_seconds

    @property
    def model_name(self) -> str:
        return self._client.model_name

    def select_tools(
        self,
        task: InvestigationTask,
        available_sources: List[SourceType],
    ) -> ModelCallResult[List[SourceType]]:
        result = self._client.complete(
            build_tool_selection_messages(task, available_sources),
            ToolSelection,
            self._timeout_seconds,
        )
        return ModelCallResult(
            result.value.selected_sources,
            result.usage,
            result.attempt_count,
        )

    def diagnose(
        self,
        task: InvestigationTask,
        evidence: List[EvidenceEnvelope],
    ) -> ModelCallResult[DiagnosisReport]:
        return self._client.complete(
            build_diagnosis_messages(task, evidence),
            DiagnosisReport,
            self._timeout_seconds,
        )
