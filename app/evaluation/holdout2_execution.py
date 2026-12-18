from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path
from threading import Lock
from time import monotonic

from app.baseline.budget import BudgetExceededError, RunBudget
from app.baseline.openai_client import OpenAIResponsesClient, SessionCostGuard
from app.baseline.retry import RetryingStructuredCompletionClient, RetryPolicy
from app.config import Settings
from app.evaluation.holdout2 import Holdout2Manifest
from app.models.evidence import SourceType


class AuditPersistenceError(RuntimeError):
    """Stop the batch when durable accounting cannot be written."""


class RunJournal:
    """Append-only request ledger independent of output validation and DB traces.

    No prompt or Golden fields are recorded. Raw provider outputs are retained.
    Each entry is fsynced before a request is dispatched or a response is validated.
    """

    def __init__(self, path: Path, run_id: str, max_steps: int | None = None) -> None:
        self.path = path
        self.run_id = run_id
        self.events: list[dict] = []
        self._lock = Lock()
        self._failed = False
        self._max_steps = max_steps
        self._steps = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8"):
            pass

    def observe(self, event: dict) -> None:
        payload = {"run_id": self.run_id, "kind": "model", **event}
        with self._lock:
            if self._failed:
                raise AuditPersistenceError("PP-H2 attempt ledger is already unavailable")
            if payload["status"] == "started" and payload["kind"] in {"model", "tool"}:
                if self._max_steps is not None and self._steps >= self._max_steps:
                    raise BudgetExceededError("evaluation dispatch step limit exhausted")
                self._steps += 1
            try:
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
            except OSError as error:
                self._failed = True
                raise AuditPersistenceError("durable PP-H2 attempt ledger failed") from error
            self.events.append(payload)

    def stats(self) -> dict:
        starts = {
            row["attempt_id"]: row
            for row in self.events
            if row["kind"] == "model" and row["status"] == "started"
        }
        responses = {
            row["attempt_id"]: row
            for row in self.events
            if row["kind"] == "model" and row["status"] == "response"
        }
        return {
            "model_call_count": len(starts),
            "professional_agent_call_count": sum(
                row["kind"] == "specialist" and row["status"] == "started" for row in self.events
            ),
            "tool_call_count": sum(
                row["kind"] == "tool" and row["status"] == "started" for row in self.events
            ),
            "input_tokens": sum(row["input_tokens"] for row in responses.values()),
            "output_tokens": sum(row["output_tokens"] for row in responses.values()),
            "estimated_cost_usd": str(
                sum(
                    (Decimal(row["estimated_cost_usd"]) for row in responses.values()), Decimal("0")
                )
            ),
            "budget_accounted_cost_usd": str(
                sum(
                    (
                        Decimal(responses[key]["estimated_cost_usd"])
                        if key in responses
                        else Decimal(row["reserved_usd"])
                        for key, row in starts.items()
                    ),
                    Decimal("0"),
                )
            ),
            "usage_unknown_attempts": len(starts.keys() - responses.keys()),
            "provider_outputs": list(responses.values()),
            "attempt_ledger": list(self.events),
            "selected_sources": list(
                dict.fromkeys(
                    SourceType(row["source"])
                    for row in self.events
                    if row["kind"] == "tool" and row["status"] == "started"
                )
            ),
            "available_evidence_ids": sorted(
                {
                    evidence_id
                    for row in self.events
                    if row["kind"] == "tool" and row["status"] == "completed"
                    for evidence_id in row["evidence_ids"]
                }
            ),
        }


def frozen_run_budget(manifest: Holdout2Manifest) -> RunBudget:
    contract = manifest.budget
    return RunBudget(
        max_steps=contract.max_steps,
        max_input_tokens=contract.max_input_tokens,
        max_output_tokens=contract.max_output_tokens,
        max_cost_usd=contract.max_cost_usd,
        timeout_seconds=contract.timeout_seconds,
    )


def make_run_client(
    settings: Settings,
    manifest: Holdout2Manifest,
    guard: SessionCostGuard,
    journal: RunJournal,
    *,
    deadline: float | None = None,
    sdk_client=None,
):
    contract = manifest.budget
    raw = OpenAIResponsesClient(
        settings.openai_api_key or "",
        manifest.model_name,
        guard,
        reasoning_effort=manifest.reasoning_effort,
        max_output_tokens=contract.provider_max_output_tokens,
        sdk_client=sdk_client,
        attempt_observer=journal.observe,
        run_cost_guard=SessionCostGuard(contract.max_cost_usd),
        deadline=deadline if deadline is not None else monotonic() + contract.timeout_seconds,
        total_input_token_limit=contract.max_input_tokens,
        total_output_token_limit=contract.max_output_tokens,
    )
    return raw, RetryingStructuredCompletionClient(
        raw,
        RetryPolicy(
            max_attempts=contract.retry_max_attempts,
            backoff_seconds=contract.retry_backoff_seconds,
        ),
    )
