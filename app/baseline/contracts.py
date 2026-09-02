from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Generic, List, Protocol, TypeVar

from app.models.diagnosis import DiagnosisReport
from app.models.evidence import EvidenceEnvelope, SourceType
from app.models.investigation import InvestigationTask

T = TypeVar("T")


@dataclass(frozen=True)
class ModelUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: Decimal = Decimal("0")


@dataclass(frozen=True)
class ModelCallResult(Generic[T]):
    value: T
    usage: ModelUsage
    attempt_count: int = 1

    def __post_init__(self) -> None:
        if self.attempt_count <= 0:
            raise ValueError("attempt_count must be positive")


class SingleAgentModel(Protocol):
    @property
    def model_name(self) -> str:
        ...

    def select_tools(
        self,
        task: InvestigationTask,
        available_sources: List[SourceType],
    ) -> ModelCallResult[List[SourceType]]:
        ...

    def diagnose(
        self,
        task: InvestigationTask,
        evidence: List[EvidenceEnvelope],
    ) -> ModelCallResult[DiagnosisReport]:
        ...
