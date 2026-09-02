from decimal import Decimal

import pytest

from app.config import Settings


def test_accepts_productpulse_database() -> None:
    Settings(database_url="postgresql://localhost:5432/productpulse_dev").validate_database_target()


def test_rejects_another_project_database() -> None:
    with pytest.raises(ValueError, match="expected productpulse_dev"):
        Settings(database_url="postgresql://localhost:5432/agent_bi").validate_database_target()


@pytest.mark.parametrize(
    "settings",
    [
        Settings(
            database_url="postgresql://localhost:5432/productpulse_dev",
            connect_timeout_seconds=0,
        ),
        Settings(
            database_url="postgresql://localhost:5432/productpulse_dev",
            statement_timeout_ms=99,
        ),
    ],
)
def test_rejects_unsafe_timeout_settings(settings: Settings) -> None:
    with pytest.raises(ValueError):
        settings.validate_database_target()


def test_model_key_is_hidden_and_configuration_is_explicit() -> None:
    settings = Settings(
        database_url="postgresql://localhost:5432/productpulse_dev",
        openai_api_key="test-secret-value",
        productpulse_model="gpt-5.6-luna",
        productpulse_max_cost_usd=Decimal("1.00"),
    )
    assert "test-secret-value" not in repr(settings)
    assert settings.validate_model_configuration() == "gpt-5.6-luna"


def test_paid_run_requires_key_and_model() -> None:
    settings = Settings(database_url="postgresql://localhost:5432/productpulse_dev")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        settings.validate_model_configuration("gpt-5.6-luna")
