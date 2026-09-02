from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from langgraph.checkpoint.postgres import PostgresSaver

from app.config import Settings
from app.db import checkpoint_connection


@contextmanager
def postgres_checkpointer(
    settings: Settings,
    *,
    setup: bool = False,
) -> Iterator[PostgresSaver]:
    """Create a saver that can only access the dedicated checkpoint schema."""

    with checkpoint_connection(settings) as connection:
        saver = PostgresSaver(connection)
        if setup:
            saver.setup()
        yield saver
