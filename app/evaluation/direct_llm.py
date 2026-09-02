from __future__ import annotations

import json
from typing import List

from pydantic import Field

from app.baseline.contracts import ModelCallResult
from app.baseline.prompts import ChatMessage
from app.baseline.structured_model import StructuredCompletionClient
from app.models.diagnosis import (
    DiagnosisReport,
    RootCauseHypothesis,
    ScopeDimension,
    StrictModel,
    ValidationPlan,
)
from app.models.investigation import InvestigationTask

DIRECT_LLM_PROMPT_VERSION = "direct-llm-sanity-v0.1"


class DirectLLMSynthesis(StrictModel):
    anomaly_summary: str = Field(min_length=1)
    affected_scope: List[ScopeDimension]
    hypotheses: List[RootCauseHypothesis] = Field(min_length=1, max_length=3)
    known_facts: List[str]
    unknowns: List[str]
    validation_plan: ValidationPlan


def public_task_payload(task: InvestigationTask) -> dict:
    return {
        "investigation_id": task.investigation_id,
        "query": task.query,
        "metric_key": task.metric_key,
        "observation_start": task.observation_start.isoformat(),
        "observation_end": task.observation_end.isoformat(),
        "comparison_start": task.comparison_start.isoformat(),
        "comparison_end": task.comparison_end.isoformat(),
        "requested_scope": task.requested_scope,
        "release_hint": task.release_hint,
        "requested_action": task.requested_action.value,
    }


def build_direct_llm_messages(task: InvestigationTask) -> List[ChatMessage]:
    return [
        ChatMessage(
            role="system",
            content=(
                "You are a no-tool ProductPulse sanity-check model. You receive only "
                "the public anomaly task and have no internal product data, evidence, "
                "database, retrieval, or tools. Produce cautious hypotheses, explicitly "
                "state the missing evidence, and never claim that you inspected internal "
                "facts. All supporting_evidence_ids and contradicting_evidence_ids must "
                "be empty. Return only the requested structured schema."
            ),
        ),
        ChatMessage(
            role="user",
            content=json.dumps(
                public_task_payload(task),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ),
        ),
    ]


class DirectLLMSanityModel:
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

    def diagnose(self, task: InvestigationTask) -> ModelCallResult[DiagnosisReport]:
        result = self._client.complete(
            build_direct_llm_messages(task),
            DirectLLMSynthesis,
            self._timeout_seconds,
        )
        for hypothesis in result.value.hypotheses:
            if (
                hypothesis.supporting_evidence_ids
                or hypothesis.contradicting_evidence_ids
            ):
                raise ValueError("Direct LLM must not invent internal evidence IDs")
        report = DiagnosisReport(
            investigation_id=task.investigation_id,
            anomaly_summary=result.value.anomaly_summary,
            affected_scope=result.value.affected_scope,
            hypotheses=result.value.hypotheses,
            known_facts=result.value.known_facts,
            unknowns=result.value.unknowns,
            validation_plan=result.value.validation_plan,
            requires_human_approval=False,
        )
        return ModelCallResult(
            report,
            result.usage,
            attempt_count=result.attempt_count,
        )
