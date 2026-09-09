from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, List, Type

import pytest
from pydantic import BaseModel

from app.baseline.contracts import ModelCallResult, ModelUsage
from app.baseline.prompts import ChatMessage, build_tool_selection_messages
from app.baseline.retry import (
    RetryExhaustedError,
    RetryingStructuredCompletionClient,
    RetryPolicy,
    TransientModelError,
)
from app.baseline.structured_model import StructuredSingleAgentModel, ToolSelection
from app.models.evidence import SourceType
from app.models.investigation import InvestigationTask, RequestedAction


def _task() -> InvestigationTask:
    return InvestigationTask(
        investigation_id="investigation:test",
        query="Investigate the supplied synthetic anomaly.",
        metric_key="test_rate",
        observation_start=datetime(2026, 1, 8, tzinfo=timezone.utc),
        observation_end=datetime(2026, 1, 15, tzinfo=timezone.utc),
        comparison_start=datetime(2026, 1, 1, tzinfo=timezone.utc),
        comparison_end=datetime(2026, 1, 8, tzinfo=timezone.utc),
        requested_scope={"platforms": ["android"]},
        release_hint="v1.0",
        requested_action=RequestedAction.diagnose_only,
        data_snapshot_version="synthetic-test-v0.1",
    )


class FlakyClient:
    model_name = "fake-structured-model"

    def __init__(self) -> None:
        self.calls = 0

    def complete(
        self,
        messages: List[ChatMessage],
        response_model: Type[BaseModel],
        timeout_seconds: float,
    ) -> ModelCallResult[Any]:
        self.calls += 1
        if self.calls == 1:
            raise TransientModelError(
                "temporary provider failure",
                ModelUsage(
                    input_tokens=10,
                    output_tokens=0,
                    estimated_cost_usd=Decimal("0.001"),
                ),
            )
        return ModelCallResult(
            response_model(selected_sources=[SourceType.behavior]),
            ModelUsage(
                input_tokens=20,
                output_tokens=3,
                estimated_cost_usd=Decimal("0.002"),
            ),
        )


class InvalidRequestClient:
    model_name = "fake-structured-model"

    def __init__(self) -> None:
        self.calls = 0

    def complete(
        self,
        messages: List[ChatMessage],
        response_model: Type[BaseModel],
        timeout_seconds: float,
    ) -> ModelCallResult[Any]:
        self.calls += 1
        raise ValueError("invalid request")


class AlwaysTransientClient:
    model_name = "fake-structured-model"

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, messages, response_model, timeout_seconds):
        self.calls += 1
        raise TransientModelError(
            "temporary provider failure",
            ModelUsage(
                input_tokens=10,
                output_tokens=1,
                estimated_cost_usd=Decimal("0.001"),
            ),
        )


def test_prompt_contains_runtime_task_but_no_golden_truth() -> None:
    messages = build_tool_selection_messages(
        _task(),
        [SourceType.behavior, SourceType.feedback, SourceType.change],
    )
    combined = "\n".join(message.content for message in messages)
    assert "investigation:test" in combined
    assert "minimum evidence sources" in combined
    assert "gold_root_cause" not in combined
    assert "expected_hitl" not in combined
    assert "required_sources" not in combined


def test_retry_aggregates_failed_and_successful_usage() -> None:
    raw_client = FlakyClient()
    client = RetryingStructuredCompletionClient(
        raw_client,
        RetryPolicy(max_attempts=2, backoff_seconds=0),
    )
    result = client.complete([], ToolSelection, timeout_seconds=1)
    assert result.value.selected_sources == [SourceType.behavior]
    assert result.attempt_count == 2
    assert result.usage.input_tokens == 30
    assert result.usage.output_tokens == 3
    assert result.usage.estimated_cost_usd == Decimal("0.003")


def test_retry_does_not_repeat_non_transient_error() -> None:
    raw_client = InvalidRequestClient()
    client = RetryingStructuredCompletionClient(
        raw_client,
        RetryPolicy(max_attempts=3, backoff_seconds=0),
    )
    with pytest.raises(ValueError, match="invalid request"):
        client.complete([], ToolSelection, timeout_seconds=1)
    assert raw_client.calls == 1


def test_retry_exhaustion_preserves_all_billable_usage() -> None:
    raw_client = AlwaysTransientClient()
    client = RetryingStructuredCompletionClient(
        raw_client,
        RetryPolicy(max_attempts=2, backoff_seconds=0),
    )

    with pytest.raises(RetryExhaustedError) as captured:
        client.complete([], ToolSelection, timeout_seconds=1)

    assert raw_client.calls == 2
    assert captured.value.attempt_count == 2
    assert captured.value.usage.input_tokens == 20
    assert captured.value.usage.output_tokens == 2
    assert captured.value.usage.estimated_cost_usd == Decimal("0.002")


def test_structured_model_uses_frozen_selection_schema() -> None:
    raw_client = FlakyClient()
    raw_client.calls = 1
    model = StructuredSingleAgentModel(raw_client, timeout_seconds=2)
    result = model.select_tools(
        _task(),
        [SourceType.behavior, SourceType.feedback, SourceType.change],
    )
    assert result.value == [SourceType.behavior]
