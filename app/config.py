from __future__ import annotations

import os
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from dotenv import load_dotenv

EXPECTED_DATABASE_NAME = "productpulse_dev"


@dataclass(frozen=True)
class Settings:
    database_url: str
    openai_api_key: Optional[str] = field(default=None, repr=False)
    productpulse_model: Optional[str] = None
    productpulse_max_cost_usd: Decimal = Decimal("1.00")
    runtime_role: str = "productpulse_runtime_reader"
    trace_writer_role: str = "productpulse_trace_writer"
    evaluator_role: str = "productpulse_evaluator"
    checkpoint_writer_role: str = "productpulse_checkpoint_writer"
    workflow_writer_role: str = "productpulse_workflow_writer"
    connect_timeout_seconds: int = 3
    statement_timeout_ms: int = 5000

    @classmethod
    def from_env(cls, dotenv_path: Path | str = ".env") -> "Settings":
        load_dotenv(dotenv_path=dotenv_path, override=False)
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            raise RuntimeError("DATABASE_URL is required")
        raw_cost = os.getenv("PRODUCTPULSE_MAX_COST_USD", "1.00")
        try:
            max_cost = Decimal(raw_cost)
        except InvalidOperation as error:
            raise ValueError("PRODUCTPULSE_MAX_COST_USD must be a decimal") from error
        settings = cls(
            database_url=database_url,
            openai_api_key=os.getenv("OPENAI_API_KEY") or None,
            productpulse_model=os.getenv("PRODUCTPULSE_MODEL") or None,
            productpulse_max_cost_usd=max_cost,
        )
        settings.validate_database_target()
        return settings

    def validate_model_configuration(self, model_override: str | None = None) -> str:
        model = model_override or self.productpulse_model
        if not self.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for a paid model run")
        if not model:
            raise RuntimeError("A model must be provided for a paid model run")
        if self.productpulse_max_cost_usd <= 0:
            raise ValueError("PRODUCTPULSE_MAX_COST_USD must be positive")
        return model

    def validate_database_target(self) -> None:
        parsed = urlparse(self.database_url)
        database_name = parsed.path.lstrip("/")
        if database_name != EXPECTED_DATABASE_NAME:
            raise ValueError(
                f"Refusing database {database_name or '<missing>'}; "
                f"expected {EXPECTED_DATABASE_NAME}"
            )
        if not 1 <= self.connect_timeout_seconds <= 30:
            raise ValueError("connect_timeout_seconds must be between 1 and 30")
        if not 100 <= self.statement_timeout_ms <= 60000:
            raise ValueError("statement_timeout_ms must be between 100 and 60000")
