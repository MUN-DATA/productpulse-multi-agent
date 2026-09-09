from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.baseline.budget import BudgetExceededError
from app.baseline.openai_client import (
    OpenAIResponsesClient,
    SessionCostGuard,
    StructuredOutputValidationError,
)
from app.baseline.prompts import ChatMessage
from app.baseline.structured_model import ToolSelection


class FakeResponses:
    def __init__(
        self,
        output_text: str = '{"selected_sources":["behavior","change"]}',
    ) -> None:
        self.request = None
        self.output_text = output_text

    def create(self, **kwargs):
        self.request = kwargs
        return SimpleNamespace(
            output_text=self.output_text,
            usage=SimpleNamespace(input_tokens=1000, output_tokens=500),
        )


class FakeSDK:
    def __init__(self, output_text: str | None = None) -> None:
        self.responses = FakeResponses(output_text) if output_text else FakeResponses()


def test_openai_client_uses_responses_strict_schema_and_records_cost() -> None:
    sdk = FakeSDK()
    guard = SessionCostGuard(Decimal("1.00"))
    client = OpenAIResponsesClient(
        "not-a-real-key",
        "gpt-5.6-luna",
        guard,
        max_output_tokens=600,
        sdk_client=sdk,
    )
    result = client.complete(
        [ChatMessage(role="system", content="test")],
        ToolSelection,
        timeout_seconds=5,
    )

    assert [source.value for source in result.value.selected_sources] == [
        "behavior",
        "change",
    ]
    assert result.usage.input_tokens == 1000
    assert result.usage.output_tokens == 500
    assert result.usage.estimated_cost_usd == Decimal("0.0008")
    assert guard.spent_usd == Decimal("0.0008")
    assert sdk.responses.request["model"] == "gpt-5.6-luna"
    assert sdk.responses.request["store"] is False
    assert sdk.responses.request["max_output_tokens"] == 600
    assert sdk.responses.request["text"]["format"]["strict"] is True
    assert (
        sdk.responses.request["text"]["format"]["schema"]["additionalProperties"]
        is False
    )


def test_session_guard_refuses_request_before_provider_call() -> None:
    sdk = FakeSDK()
    client = OpenAIResponsesClient(
        "not-a-real-key",
        "gpt-5.6-sol",
        SessionCostGuard(Decimal("0.001")),
        max_output_tokens=600,
        sdk_client=sdk,
    )
    with pytest.raises(BudgetExceededError, match="batch budget"):
        client.complete(
            [ChatMessage(role="system", content="test")],
            ToolSelection,
            timeout_seconds=5,
        )
    assert sdk.responses.request is None


def test_session_guard_can_resume_already_spent_budget() -> None:
    guard = SessionCostGuard(Decimal("1.00"), Decimal("0.25"))
    guard.reserve(Decimal("0.50"))
    guard.settle(Decimal("0.50"), Decimal("0.40"))
    assert guard.spent_usd == Decimal("0.65")
    with pytest.raises(BudgetExceededError):
        guard.reserve(Decimal("0.36"))


def test_client_rejects_model_without_frozen_price() -> None:
    with pytest.raises(ValueError, match="frozen price"):
        OpenAIResponsesClient(
            "not-a-real-key",
            "unknown-model",
            SessionCostGuard(Decimal("1.00")),
            sdk_client=FakeSDK(),
        )


def test_invalid_billable_output_preserves_usage_and_raw_response() -> None:
    sdk = FakeSDK('{"selected_sources":["not-a-source"]}')
    guard = SessionCostGuard(Decimal("1.00"))
    client = OpenAIResponsesClient(
        "not-a-real-key",
        "gpt-5.6-sol",
        guard,
        max_output_tokens=600,
        sdk_client=sdk,
    )

    with pytest.raises(StructuredOutputValidationError) as caught:
        client.complete(
            [ChatMessage(role="system", content="test")],
            ToolSelection,
            timeout_seconds=5,
        )

    assert caught.value.usage.input_tokens == 1000
    assert caught.value.usage.output_tokens == 500
    assert caught.value.usage.estimated_cost_usd == Decimal("0.014")
    assert caught.value.raw_output == '{"selected_sources":["not-a-source"]}'
    assert guard.spent_usd == Decimal("0.014")
