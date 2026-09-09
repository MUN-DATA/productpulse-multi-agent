from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from time import sleep
from typing import List, Type, TypeVar

from pydantic import BaseModel

from app.baseline.contracts import ModelCallResult, ModelUsage
from app.baseline.prompts import ChatMessage
from app.baseline.structured_model import StructuredCompletionClient

T = TypeVar("T", bound=BaseModel)


class TransientModelError(RuntimeError):
    def __init__(self, message: str, usage: ModelUsage = ModelUsage()) -> None:
        super().__init__(message)
        self.usage = usage


class RetryExhaustedError(TransientModelError):
    def __init__(
        self,
        message: str,
        usage: ModelUsage,
        *,
        attempt_count: int,
    ) -> None:
        super().__init__(message, usage)
        self.attempt_count = attempt_count


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 2
    backoff_seconds: float = 0.25

    def __post_init__(self) -> None:
        if not 1 <= self.max_attempts <= 3:
            raise ValueError("max_attempts must be between 1 and 3")
        if not 0 <= self.backoff_seconds <= 5:
            raise ValueError("backoff_seconds must be between 0 and 5")


class RetryingStructuredCompletionClient:
    def __init__(
        self,
        client: StructuredCompletionClient,
        policy: RetryPolicy = RetryPolicy(),
    ) -> None:
        self._client = client
        self._policy = policy

    @property
    def model_name(self) -> str:
        return self._client.model_name

    def complete(
        self,
        messages: List[ChatMessage],
        response_model: Type[T],
        timeout_seconds: float,
    ) -> ModelCallResult[T]:
        input_tokens = 0
        output_tokens = 0
        cost = Decimal("0")
        for attempt in range(1, self._policy.max_attempts + 1):
            try:
                result = self._client.complete(messages, response_model, timeout_seconds)
                return ModelCallResult(
                    result.value,
                    ModelUsage(
                        input_tokens=input_tokens + result.usage.input_tokens,
                        output_tokens=output_tokens + result.usage.output_tokens,
                        estimated_cost_usd=cost + result.usage.estimated_cost_usd,
                    ),
                    attempt_count=attempt,
                )
            except TransientModelError as error:
                input_tokens += error.usage.input_tokens
                output_tokens += error.usage.output_tokens
                cost += error.usage.estimated_cost_usd
                if attempt == self._policy.max_attempts:
                    raise RetryExhaustedError(
                        f"transient model error exhausted {attempt} attempts",
                        ModelUsage(
                            input_tokens=input_tokens,
                            output_tokens=output_tokens,
                            estimated_cost_usd=cost,
                        ),
                        attempt_count=attempt,
                    ) from error
                if self._policy.backoff_seconds:
                    sleep(self._policy.backoff_seconds * attempt)
        raise AssertionError("retry loop must return or raise")
