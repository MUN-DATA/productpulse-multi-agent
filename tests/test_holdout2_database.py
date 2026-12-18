from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest

from app.config import Settings
from app.evaluation.holdout2 import load_holdout2_manifest
from app.evaluation.holdout2_preflight import assert_holdout2_database_ready

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)


def test_holdout2_database_matches_frozen_manifest_and_truth() -> None:
    suite = load_holdout2_manifest(Path("evaluation/suites/holdout-v0.2.json"))
    assert_holdout2_database_ready(Settings(database_url=DATABASE_URL), suite)


def test_holdout2_truth_is_not_visible_to_runtime_role() -> None:
    with psycopg.connect(DATABASE_URL) as connection:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("SET LOCAL ROLE productpulse_runtime_reader")
                connection.execute(
                    "SELECT evidence_role_truth FROM evaluation.holdout2_truth LIMIT 1"
                ).fetchone()


def test_evaluator_role_is_not_a_runtime_data_source() -> None:
    with psycopg.connect(DATABASE_URL) as connection:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("SET LOCAL ROLE productpulse_evaluator")
                connection.execute("SELECT query FROM runtime.investigations LIMIT 1").fetchone()
