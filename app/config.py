from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

EXPECTED_DATABASE_NAME = "productpulse_dev"


@dataclass(frozen=True)
class Settings:
    database_url: str
    runtime_role: str = "productpulse_runtime_reader"
    trace_writer_role: str = "productpulse_trace_writer"
    connect_timeout_seconds: int = 3
    statement_timeout_ms: int = 5000

    @classmethod
    def from_env(cls) -> "Settings":
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            raise RuntimeError("DATABASE_URL is required")
        settings = cls(database_url=database_url)
        settings.validate_database_target()
        return settings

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
