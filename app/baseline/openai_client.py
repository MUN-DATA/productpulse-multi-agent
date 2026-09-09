from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List, Type, TypeVar

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)
from pydantic import BaseModel

from app.baseline.budget import BudgetExceededError
from app.baseline.contracts import ModelCallResult, ModelUsage
from app.baseline.prompts import ChatMessage
from app.baseline.retry import TransientModelError

T = TypeVar("T", bound=BaseModel)


class StructuredOutputValidationError(ValueError):
    """A billable provider response that failed the local Pydantic contract."""

    def __init__(self, message: str, usage: ModelUsage, raw_output: str) -> None:
        super().__init__(message)
        self.usage = usage
        self.raw_output = raw_output


@dataclass(frozen=True)
class ModelPrice:
    input_per_million_usd: Decimal
    output_per_million_usd: Decimal


# Snapshot from the official OpenAI model pages, checked 2026-08-27.
MODEL_PRICES: Dict[str, ModelPrice] = {
    "gpt-5.6-luna": ModelPrice(Decimal("0.20"), Decimal("1.20")),
    "gpt-5.6-sol": ModelPrice(Decimal("4.00"), Decimal("20.00")),
}


class SessionCostGuard:
    """Pre-authorize calls against one process-wide paid evaluation budget."""

    def __init__(
        self,
        max_cost_usd: Decimal,
        initial_spent_usd: Decimal = Decimal("0"),
    ) -> None:
        if max_cost_usd <= 0:
            raise ValueError("max_cost_usd must be positive")
        if initial_spent_usd < 0 or initial_spent_usd > max_cost_usd:
            raise ValueError("initial_spent_usd must be within the session budget")
        self.max_cost_usd = max_cost_usd
        self.spent_usd = initial_spent_usd
        self._reserved_usd = Decimal("0")

    def reserve(self, maximum_call_cost_usd: Decimal) -> None:
        if maximum_call_cost_usd < 0:
            raise ValueError("maximum_call_cost_usd must be non-negative")
        if self.spent_usd + self._reserved_usd + maximum_call_cost_usd > self.max_cost_usd:
            raise BudgetExceededError(
                "session cost guard refused a request that could exceed the batch budget"
            )
        self._reserved_usd += maximum_call_cost_usd

    def settle(self, reserved_usd: Decimal, actual_cost_usd: Decimal) -> None:
        self._reserved_usd -= reserved_usd
        self.spent_usd += actual_cost_usd
        if self.spent_usd > self.max_cost_usd:
            raise BudgetExceededError("provider usage exceeded the session cost budget")

    def release(self, reserved_usd: Decimal) -> None:
        self._reserved_usd -= reserved_usd


class OpenAIResponsesClient:
    def __init__(
        self,
        api_key: str,
        model_name: str,
        cost_guard: SessionCostGuard,
        *,
        reasoning_effort: str = "low",
        max_output_tokens: int = 1800,
        sdk_client: Any | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("api_key must not be empty")
        if model_name not in MODEL_PRICES:
            raise ValueError(f"No frozen price configured for model: {model_name}")
        if max_output_tokens <= 0:
            raise ValueError("max_output_tokens must be positive")
        self._model_name = model_name
        self._price = MODEL_PRICES[model_name]
        self._guard = cost_guard
        self._reasoning_effort = reasoning_effort
        self._max_output_tokens = max_output_tokens
        self._client = sdk_client or OpenAI(api_key=api_key)

    @property
    def model_name(self) -> str:
        return self._model_name

    def complete(
        self,
        messages: List[ChatMessage],
        response_model: Type[T],
        timeout_seconds: float,
    ) -> ModelCallResult[T]:
        schema = response_model.model_json_schema()
        input_payload = [
            {"role": message.role, "content": message.content} for message in messages
        ]
        reservation = self._maximum_call_cost(input_payload, schema)
        self._guard.reserve(reservation)
        settled = False
        try:
            response = self._client.responses.create(
                model=self._model_name,
                input=input_payload,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": response_model.__name__.lower(),
                        "strict": True,
                        "schema": schema,
                    }
                },
                reasoning={"effort": self._reasoning_effort},
                max_output_tokens=self._max_output_tokens,
                store=False,
                timeout=timeout_seconds,
            )
            usage = self._usage(response)
            settled = True
            self._guard.settle(reservation, usage.estimated_cost_usd)
            if not response.output_text:
                raise ValueError("OpenAI response contained no structured output text")
            try:
                value = response_model.model_validate_json(response.output_text)
            except Exception as error:
                raise StructuredOutputValidationError(
                    f"{response_model.__name__} rejected provider structured output: {error}",
                    usage,
                    response.output_text,
                ) from error
            return ModelCallResult(value=value, usage=usage)
        except (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError) as error:
            self._guard.release(reservation)
            raise TransientModelError(f"transient OpenAI error: {type(error).__name__}") from error
        except Exception:
            if not settled:
                self._guard.release(reservation)
            raise

    def _usage(self, response: Any) -> ModelUsage:
        input_tokens = int(response.usage.input_tokens)
        output_tokens = int(response.usage.output_tokens)
        return ModelUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=self._cost(input_tokens, output_tokens),
        )

    def _cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        million = Decimal("1000000")
        return (
            Decimal(input_tokens) * self._price.input_per_million_usd
            + Decimal(output_tokens) * self._price.output_per_million_usd
        ) / million

    def _maximum_call_cost(
        self,
        input_payload: List[Dict[str, str]],
        schema: Dict[str, Any],
    ) -> Decimal:
        # UTF-8 bytes plus a fixed protocol margin is a deliberately conservative
        # local upper estimate for input tokens. Output is bounded by the API request.
        serialized = json.dumps(
            {"input": input_payload, "schema": schema},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        estimated_max_input_tokens = len(serialized.encode("utf-8")) + 2048
        return self._cost(estimated_max_input_tokens, self._max_output_tokens)
