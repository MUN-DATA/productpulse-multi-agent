from __future__ import annotations

from enum import Enum


class CorePath(str, Enum):
    no_reviewer = "no_reviewer"
    experimental_reviewer = "experimental_reviewer"


DEFAULT_CORE_PATH = CorePath.no_reviewer


def select_core_path(*, enable_experimental_reviewer: bool = False) -> CorePath:
    """Make the Phase 5 Go/No-Go decision executable and easy to audit."""

    if enable_experimental_reviewer:
        return CorePath.experimental_reviewer
    return DEFAULT_CORE_PATH
