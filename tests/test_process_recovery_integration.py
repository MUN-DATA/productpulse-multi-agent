from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import psycopg

from app.config import Settings
from app.multi_agent.checkpoint import postgres_checkpointer

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"
)
FORCED_EXIT_CODE = 86
PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKER_PATH = PROJECT_ROOT / "scripts" / "recovery_probe_worker.py"


def _run_worker(mode: str, thread_id: str) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["DATABASE_URL"] = DATABASE_URL
    return subprocess.run(
        [
            sys.executable,
            str(WORKER_PATH),
            mode,
            "--thread-id",
            thread_id,
        ],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def _cleanup(thread_id: str, *, checkpoint: bool = False) -> None:
    with psycopg.connect(DATABASE_URL) as connection:
        rows = connection.execute(
            "SELECT artifact_id FROM runtime.approval_decisions "
            "WHERE thread_id = %s AND artifact_id IS NOT NULL",
            (thread_id,),
        ).fetchall()
        connection.execute(
            "DELETE FROM runtime.approval_decisions WHERE thread_id = %s",
            (thread_id,),
        )
        for row in rows:
            connection.execute(
                "DELETE FROM runtime.mock_artifacts WHERE artifact_id = %s",
                (row[0],),
            )
    if checkpoint:
        with postgres_checkpointer(Settings(database_url=DATABASE_URL)) as saver:
            saver.delete_thread(thread_id)


def test_new_process_resumes_workflow_paused_before_approval() -> None:
    thread_id = f"process-restart-{uuid4()}"
    try:
        terminated = _run_worker("pause-then-terminate", thread_id)
        assert terminated.returncode == FORCED_EXIT_CODE, terminated.stderr

        resumed = _run_worker("resume-after-restart", thread_id)
        assert resumed.returncode == 0, resumed.stderr
        write = json.loads(resumed.stdout)
        assert write["artifact_id"] is not None
        assert write["created"] is True

        with psycopg.connect(DATABASE_URL) as connection:
            decision_count = connection.execute(
                "SELECT count(*) FROM runtime.approval_decisions WHERE thread_id = %s",
                (thread_id,),
            ).fetchone()[0]
        assert decision_count == 1
    finally:
        _cleanup(thread_id, checkpoint=True)


def test_retry_after_committed_write_and_lost_response_does_not_duplicate() -> None:
    thread_id = f"response-loss-{uuid4()}"
    try:
        terminated = _run_worker("commit-then-lose-response", thread_id)
        assert terminated.returncode == FORCED_EXIT_CODE, terminated.stderr

        replayed = _run_worker("replay-after-response-loss", thread_id)
        assert replayed.returncode == 0, replayed.stderr
        write = json.loads(replayed.stdout)
        assert write["artifact_id"] is not None
        assert write["created"] is False

        with psycopg.connect(DATABASE_URL) as connection:
            counts = connection.execute(
                "SELECT count(*), count(artifact_id) FROM runtime.approval_decisions "
                "WHERE thread_id = %s",
                (thread_id,),
            ).fetchone()
            artifact_count = connection.execute(
                "SELECT count(*) FROM runtime.mock_artifacts WHERE artifact_id = %s",
                (write["artifact_id"],),
            ).fetchone()[0]
        assert counts == (1, 1)
        assert artifact_count == 1
    finally:
        _cleanup(thread_id)


def test_node_replay_after_commit_before_checkpoint_does_not_duplicate_write() -> None:
    thread_id = f"node-replay-{uuid4()}"
    try:
        paused = _run_worker("pause-then-terminate", thread_id)
        assert paused.returncode == FORCED_EXIT_CODE, paused.stderr

        terminated = _run_worker("resume-then-terminate-after-write", thread_id)
        assert terminated.returncode == FORCED_EXIT_CODE, terminated.stderr

        replayed = _run_worker("resume-after-restart", thread_id)
        assert replayed.returncode == 0, replayed.stderr
        write = json.loads(replayed.stdout)
        assert write["artifact_id"] is not None
        assert write["created"] is False

        with psycopg.connect(DATABASE_URL) as connection:
            decision_count = connection.execute(
                "SELECT count(*) FROM runtime.approval_decisions WHERE thread_id = %s",
                (thread_id,),
            ).fetchone()[0]
            artifact_count = connection.execute(
                "SELECT count(*) FROM runtime.mock_artifacts WHERE artifact_id = %s",
                (write["artifact_id"],),
            ).fetchone()[0]
        assert (decision_count, artifact_count) == (1, 1)
    finally:
        _cleanup(thread_id, checkpoint=True)
