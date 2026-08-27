from decimal import Decimal

import pytest

from app.baseline.budget import BudgetExceededError, BudgetTracker, RunBudget
from app.baseline.contracts import ModelUsage


def test_budget_tracks_steps_tokens_and_cost() -> None:
    tracker = BudgetTracker(RunBudget())
    assert tracker.reserve_step() == 1
    tracker.consume_model_usage(
        ModelUsage(
            input_tokens=100,
            output_tokens=25,
            estimated_cost_usd=Decimal("0.01"),
        )
    )
    assert tracker.used_steps == 1
    assert tracker.input_tokens == 100
    assert tracker.output_tokens == 25
    assert tracker.estimated_cost_usd == Decimal("0.01")


def test_budget_rejects_excess_steps() -> None:
    tracker = BudgetTracker(RunBudget(max_steps=1))
    tracker.reserve_step()
    with pytest.raises(BudgetExceededError, match="step"):
        tracker.reserve_step()


@pytest.mark.parametrize(
    "usage",
    [
        ModelUsage(input_tokens=11),
        ModelUsage(output_tokens=11),
        ModelUsage(estimated_cost_usd=Decimal("0.11")),
    ],
)
def test_budget_rejects_model_usage_over_limit(usage: ModelUsage) -> None:
    tracker = BudgetTracker(
        RunBudget(
            max_input_tokens=10,
            max_output_tokens=10,
            max_cost_usd=Decimal("0.10"),
        )
    )
    with pytest.raises(BudgetExceededError):
        tracker.consume_model_usage(usage)
