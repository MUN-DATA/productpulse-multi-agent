from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from time import monotonic
from typing import Any, Callable, Dict, List, Type, TypeVar
from uuid import uuid4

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
        attempt_observer: Callable[[dict], None] | None = None,
        run_cost_guard: SessionCostGuard | None = None,
        deadline: float | None = None,
        total_input_token_limit: int | None = None,
        total_output_token_limit: int | None = None,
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
        if sdk_client is not None and getattr(sdk_client, "max_retries", 0) != 0:
            raise ValueError("SDK retries must be disabled; application owns retry limits")
        self._client = sdk_client or OpenAI(api_key=api_key, max_retries=0)
        self._observer = attempt_observer
        self._run_guard = run_cost_guard
        self._deadline = deadline
        self._remaining_input = total_input_token_limit
        self._remaining_output = total_output_token_limit

    @property
    def model_name(self) -> str:
        return self._model_name

    def close(self) -> None:
        self._client.close()

    def complete(
        self,
        messages: List[ChatMessage],
        response_model: Type[T],
        timeout_seconds: float,
    ) -> ModelCallResult[T]:
        schema = response_model.model_json_schema()
        input_payload = [{"role": message.role, "content": message.content} for message in messages]
        maximum_input = (
            len(
                json.dumps(
                    {"input": input_payload, "schema": schema},
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode("utf-8")
            )
            + 2048
        )
        output_limit = self._max_output_tokens
        if self._remaining_input is not None and maximum_input > self._remaining_input:
            raise BudgetExceededError("input token reservation exceeds remaining workflow budget")
        if self._remaining_output is not None:
            output_limit = min(output_limit, self._remaining_output)
        if output_limit <= 0:
            raise BudgetExceededError("output token budget exhausted before provider call")
        reservation = self._cost(maximum_input, output_limit)
        if self._deadline is not None:
            timeout_seconds = min(timeout_seconds, self._deadline - monotonic())
            if timeout_seconds <= 0:
                raise BudgetExceededError("workflow deadline exhausted before provider call")
        if self._run_guard is not None:
            self._run_guard.reserve(reservation)
        try:
            self._guard.reserve(reservation)
        except Exception:
            if self._run_guard is not None:
                self._run_guard.release(reservation)
            raise
        settled = False
        dispatched = False
        attempt_id = str(uuid4())

        def emit(**payload: Any) -> None:
            if self._observer is not None:
                self._observer(
                    {"attempt_id": attempt_id, "schema": response_model.__name__, **payload}
                )

        try:
            emit(status="started", reserved_usd=str(reservation))
            dispatched = True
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
                max_output_tokens=output_limit,
                store=False,
                timeout=timeout_seconds,
            )
            usage = self._usage(response)
            self._consume_tokens(usage.input_tokens, usage.output_tokens)
            settled = True
            emit(
                status="response",
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                estimated_cost_usd=str(usage.estimated_cost_usd),
                budget_accounted_cost_usd=str(usage.estimated_cost_usd),
                raw_output=response.output_text or "",
                response_id=getattr(response, "id", None),
            )
            self._guard.settle(reservation, usage.estimated_cost_usd)
            if self._run_guard is not None:
                self._run_guard.settle(reservation, usage.estimated_cost_usd)
            if not response.output_text:
                raise StructuredOutputValidationError(
                    "OpenAI response contained no structured output text", usage, ""
                )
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
            # A sent request without usage is not proven free. Reserve its worst-case
            # estimate in both guards and preserve the uncertainty in the ledger.
            settled = True
            self._consume_tokens(maximum_input, output_limit)
            emit(
                status="usage_unknown",
                error_type=type(error).__name__,
                budget_accounted_cost_usd=str(reservation),
            )
            self._guard.settle(reservation, reservation)
            if self._run_guard is not None:
                self._run_guard.settle(reservation, reservation)
            raise TransientModelError(f"transient OpenAI error: {type(error).__name__}") from error
        except Exception:
            if not settled:
                if dispatched:
                    self._consume_tokens(maximum_input, output_limit)
                    emit(status="usage_unknown", budget_accounted_cost_usd=str(reservation))
                    self._guard.settle(reservation, reservation)
                    if self._run_guard is not None:
                        self._run_guard.settle(reservation, reservation)
                else:
                    self._guard.release(reservation)
                    if self._run_guard is not None:
                        self._run_guard.release(reservation)
            raise

    def _consume_tokens(self, input_tokens: int, output_tokens: int) -> None:
        if self._remaining_input is not None:
            self._remaining_input -= input_tokens
        if self._remaining_output is not None:
            self._remaining_output -= output_tokens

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
