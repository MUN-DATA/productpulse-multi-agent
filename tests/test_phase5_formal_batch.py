from decimal import Decimal

import pytest

from app.baseline.openai_client import SessionCostGuard
from app.evaluation.formal_preflight import validate_authorized_cost


def test_formal_batch_cost_must_not_exceed_local_configured_cap() -> None:
    assert validate_authorized_cost("1.00", Decimal("1.00")) == Decimal("1.00")

    with pytest.raises(ValueError, match="exceeds configured"):
        validate_authorized_cost("1.01", Decimal("1.00"))


@pytest.mark.parametrize("value", ["0", "-1", "not-money"])
def test_formal_batch_rejects_invalid_authorized_cost(value: str) -> None:
    with pytest.raises(ValueError, match="authorized cost"):
        validate_authorized_cost(value, Decimal("1.00"))


def test_resumed_batch_guard_includes_verified_prior_spend() -> None:
    guard = SessionCostGuard(Decimal("1.00"), Decimal("0.677300"))

    assert guard.spent_usd == Decimal("0.677300")
