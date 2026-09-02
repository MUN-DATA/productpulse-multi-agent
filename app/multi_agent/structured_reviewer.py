from __future__ import annotations

from app.baseline.contracts import ModelCallResult
from app.baseline.structured_model import StructuredCompletionClient
from app.models.evidence import EvidenceEnvelope
from app.models.investigation import InvestigationTask
from app.multi_agent.review import ReviewDraft, ReviewerModel
from app.multi_agent.reviewer_prompts import build_reviewer_messages


class StructuredReviewerModel(ReviewerModel):
    def __init__(
        self,
        client: StructuredCompletionClient,
        *,
        timeout_seconds: float = 45.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._client = client
        self._timeout_seconds = timeout_seconds

    @property
    def model_name(self) -> str:
        return self._client.model_name

    def review(
        self,
        task: InvestigationTask,
        evidence: list[EvidenceEnvelope],
        review_round: int,
    ) -> ModelCallResult[ReviewDraft]:
        return self._client.complete(
            build_reviewer_messages(task, evidence, review_round),
            ReviewDraft,
            self._timeout_seconds,
        )
