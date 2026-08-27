from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

EIGHT_DECIMAL_PLACES = Decimal("0.00000001")


@dataclass(frozen=True)
class RateComparison:
    observed: Decimal
    comparison: Decimal
    delta_absolute: Decimal
    delta_relative: Optional[Decimal]


def _rate(numerator: int, denominator: int) -> Decimal:
    if numerator < 0:
        raise ValueError("numerator must be non-negative")
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    if numerator > denominator:
        raise ValueError("numerator cannot exceed denominator for a rate")
    return (Decimal(numerator) / Decimal(denominator)).quantize(EIGHT_DECIMAL_PLACES)


def compare_rates(
    numerator: int,
    denominator: int,
    comparison_numerator: int,
    comparison_denominator: int,
) -> RateComparison:
    observed = _rate(numerator, denominator)
    comparison = _rate(comparison_numerator, comparison_denominator)
    delta_absolute = (observed - comparison).quantize(EIGHT_DECIMAL_PLACES)
    delta_relative = None
    if comparison != 0:
        delta_relative = (delta_absolute / comparison).quantize(EIGHT_DECIMAL_PLACES)
    return RateComparison(
        observed=observed,
        comparison=comparison,
        delta_absolute=delta_absolute,
        delta_relative=delta_relative,
    )
