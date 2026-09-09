from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Protocol

from psycopg.types.json import Jsonb

from app.baseline.budget import BudgetTracker, RunBudget
from app.config import Settings
from app.db import trace_write_connection
from app.models.diagnosis import DiagnosisReport


@dataclass(frozen=True)
class StepTrace:
    step_id: str
    run_id: str
    step_index: int
    step_kind: str
    step_name: str
    status: str
    started_at: datetime
    completed_at: datetime
    latency_ms: int
    input_summary: Dict[str, Any]
    output_summary: Dict[str, Any] | None
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: Decimal = Decimal("0")
    error_type: str | None = None
    error_message: str | None = None


class TraceRepository(Protocol):
    def start_run(
        self,
        run_id: str,
        investigation_id: str,
        model_name: str,
        prompt_version: str,
        budget: RunBudget,
        started_at: datetime,
        is_dry_run: bool,
    ) -> None:
        ...

    def record_step(self, step: StepTrace) -> None:
        ...

    def finish_run(
        self,
        run_id: str,
        status: str,
        completed_at: datetime,
        tracker: BudgetTracker,
        selected_sources: List[str],
        report: DiagnosisReport | None,
        error: Exception | None,
    ) -> None:
        ...


class InMemoryTraceRepository:
    def __init__(self) -> None:
        self.runs: Dict[str, Dict[str, Any]] = {}
        self.steps: List[StepTrace] = []

    def start_run(
        self,
        run_id: str,
        investigation_id: str,
        model_name: str,
        prompt_version: str,
        budget: RunBudget,
        started_at: datetime,
        is_dry_run: bool,
    ) -> None:
        self.runs[run_id] = {
            "investigation_id": investigation_id,
            "model_name": model_name,
            "prompt_version": prompt_version,
            "budget": budget,
            "started_at": started_at,
            "status": "running",
            "is_dry_run": is_dry_run,
        }

    def record_step(self, step: StepTrace) -> None:
        self.steps.append(step)

    def finish_run(
        self,
        run_id: str,
        status: str,
        completed_at: datetime,
        tracker: BudgetTracker,
        selected_sources: List[str],
        report: DiagnosisReport | None,
        error: Exception | None,
    ) -> None:
        self.runs[run_id].update(
            {
                "status": status,
                "completed_at": completed_at,
                "used_steps": tracker.used_steps,
                "input_tokens": tracker.input_tokens,
                "output_tokens": tracker.output_tokens,
                "estimated_cost_usd": tracker.estimated_cost_usd,
                "selected_sources": selected_sources,
                "report": report,
                "error": error,
            }
        )


class PostgresTraceRepository:
    def __init__(self, settings: Settings, *, approach: str = "single_agent") -> None:
        if approach not in {
            "direct_llm",
            "single_agent",
            "multi_agent",
            "no_reviewer",
        }:
            raise ValueError("Unsupported trace approach")
        self._settings = settings
        self._approach = approach

    def start_run(
        self,
        run_id: str,
        investigation_id: str,
        model_name: str,
        prompt_version: str,
        budget: RunBudget,
        started_at: datetime,
        is_dry_run: bool,
    ) -> None:
        with trace_write_connection(self._settings) as connection:
            connection.execute(
                """
                INSERT INTO runtime.agent_runs (
                    run_id, investigation_id, approach, status, model_name,
                    prompt_version, max_steps, max_input_tokens, max_output_tokens,
                    max_cost_usd, started_at, is_dry_run
                ) VALUES (%s, %s, %s, 'running', %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    run_id,
                    investigation_id,
                    self._approach,
                    model_name,
                    prompt_version,
                    budget.max_steps,
                    budget.max_input_tokens,
                    budget.max_output_tokens,
                    budget.max_cost_usd,
                    started_at,
                    is_dry_run,
                ),
            )

    def record_step(self, step: StepTrace) -> None:
        with trace_write_connection(self._settings) as connection:
            connection.execute(
                """
                INSERT INTO runtime.agent_steps (
                    step_id, run_id, step_index, step_kind, step_name, status,
                    started_at, completed_at, latency_ms, input_summary,
                    output_summary, input_tokens, output_tokens, estimated_cost_usd,
                    error_type, error_message
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    step.step_id,
                    step.run_id,
                    step.step_index,
                    step.step_kind,
                    step.step_name,
                    step.status,
                    step.started_at,
                    step.completed_at,
                    step.latency_ms,
                    Jsonb(step.input_summary),
                    Jsonb(step.output_summary) if step.output_summary is not None else None,
                    step.input_tokens,
                    step.output_tokens,
                    step.estimated_cost_usd,
                    step.error_type,
                    step.error_message,
                ),
            )

    def finish_run(
        self,
        run_id: str,
        status: str,
        completed_at: datetime,
        tracker: BudgetTracker,
        selected_sources: List[str],
        report: DiagnosisReport | None,
        error: Exception | None,
    ) -> None:
        with trace_write_connection(self._settings) as connection:
            connection.execute(
                """
                UPDATE runtime.agent_runs
                SET status = %s,
                    completed_at = %s,
                    latency_ms = %s,
                    used_steps = %s,
                    input_tokens = %s,
                    output_tokens = %s,
                    estimated_cost_usd = %s,
                    selected_sources = %s,
                    output = %s,
                    error_type = %s,
                    error_message = %s
                WHERE run_id = %s
                """,
                (
                    status,
                    completed_at,
                    tracker.elapsed_ms(),
                    tracker.used_steps,
                    tracker.input_tokens,
                    tracker.output_tokens,
                    tracker.estimated_cost_usd,
                    selected_sources,
                    Jsonb(report.model_dump(mode="json")) if report else None,
                    type(error).__name__ if error else None,
                    str(error) if error else None,
                    run_id,
                ),
            )
