from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from time import monotonic

from app.baseline.contracts import ModelUsage


class BudgetExceededError(RuntimeError):
    pass


@dataclass(frozen=True)
class RunBudget:
    max_steps: int = 8
    max_input_tokens: int = 20_000
    max_output_tokens: int = 5_000
    max_cost_usd: Decimal = Decimal("0.50")
    timeout_seconds: float = 30.0

    def __post_init__(self) -> None:
        if self.max_steps <= 0:
            raise ValueError("max_steps must be positive")
        if self.max_input_tokens < 0 or self.max_output_tokens < 0:
            raise ValueError("token budgets must be non-negative")
        if self.max_cost_usd < 0:
            raise ValueError("max_cost_usd must be non-negative")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")


class BudgetTracker:
    def __init__(self, budget: RunBudget) -> None:
        self.budget = budget
        self.started_monotonic = monotonic()
        self.used_steps = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.estimated_cost_usd = Decimal("0")

    def reserve_step(self) -> int:
        self._check_time()
        if self.used_steps >= self.budget.max_steps:
            raise BudgetExceededError("maximum step budget exceeded")
        self.used_steps += 1
        return self.used_steps

    def consume_model_usage(self, usage: ModelUsage) -> None:
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        self.estimated_cost_usd += usage.estimated_cost_usd
        if self.input_tokens > self.budget.max_input_tokens:
            raise BudgetExceededError("input token budget exceeded")
        if self.output_tokens > self.budget.max_output_tokens:
            raise BudgetExceededError("output token budget exceeded")
        if self.estimated_cost_usd > self.budget.max_cost_usd:
            raise BudgetExceededError("cost budget exceeded")
        self._check_time()

    def elapsed_ms(self) -> int:
        return max(0, int((monotonic() - self.started_monotonic) * 1000))

    def _check_time(self) -> None:
        if monotonic() - self.started_monotonic > self.budget.timeout_seconds:
            raise BudgetExceededError("wall-clock timeout exceeded")
