from decimal import Decimal

import pytest

from app.analytics.metrics import compare_rates


def test_compare_rates_calculates_relative_drop() -> None:
    result = compare_rates(6160, 10000, 7000, 10000)
    assert result.observed == Decimal("0.61600000")
    assert result.comparison == Decimal("0.70000000")
    assert result.delta_absolute == Decimal("-0.08400000")
    assert result.delta_relative == Decimal("-0.12000000")


def test_compare_rates_does_not_divide_by_zero_baseline() -> None:
    result = compare_rates(10, 100, 0, 100)
    assert result.delta_relative is None


@pytest.mark.parametrize(
    ("numerator", "denominator"),
    [(-1, 10), (1, 0), (11, 10)],
)
def test_compare_rates_rejects_invalid_counts(numerator: int, denominator: int) -> None:
    with pytest.raises(ValueError):
        compare_rates(numerator, denominator, 1, 10)
