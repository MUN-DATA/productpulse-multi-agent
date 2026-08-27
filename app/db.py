from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg import Connection, sql

from app.config import Settings


@contextmanager
def runtime_connection(settings: Settings) -> Iterator[Connection]:
    """Yield a transaction restricted to the ProductPulse runtime reader role."""

    settings.validate_database_target()
    with psycopg.connect(
        settings.database_url,
        connect_timeout=settings.connect_timeout_seconds,
    ) as connection:
        with connection.transaction():
            connection.execute("SET TRANSACTION READ ONLY")
            connection.execute("SET LOCAL TIME ZONE 'UTC'")
            connection.execute(
                "SELECT set_config('statement_timeout', %s, true)",
                (str(settings.statement_timeout_ms),),
            )
            connection.execute(
                sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(settings.runtime_role))
            )
            yield connection


@contextmanager
def trace_write_connection(settings: Settings) -> Iterator[Connection]:
    """Yield a transaction restricted to writing agent trace tables."""

    settings.validate_database_target()
    with psycopg.connect(
        settings.database_url,
        connect_timeout=settings.connect_timeout_seconds,
    ) as connection:
        with connection.transaction():
            connection.execute("SET LOCAL TIME ZONE 'UTC'")
            connection.execute(
                "SELECT set_config('statement_timeout', %s, true)",
                (str(settings.statement_timeout_ms),),
            )
            connection.execute(
                sql.SQL("SET LOCAL ROLE {}").format(
                    sql.Identifier(settings.trace_writer_role)
                )
            )
            yield connection
