from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict
from uuid import uuid4

from app.baseline.budget import BudgetTracker, RunBudget
from app.baseline.contracts import ModelUsage
from app.models.diagnosis import DiagnosisReport
from app.observability.trace import StepTrace, TraceRepository


@dataclass(frozen=True)
class MultiAgentRunResult:
    run_id: str
    status: str
    state: Dict[str, Any]
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: Decimal
    latency_ms: int


class MultiAgentRunner:
    def __init__(
        self,
        *,
        graph: Any,
        traces: TraceRepository,
        model_name: str,
        prompt_version: str,
        budget: RunBudget | None = None,
        is_dry_run: bool = False,
    ) -> None:
        self._graph = graph
        self._traces = traces
        self._model_name = model_name
        self._prompt_version = prompt_version
        self._budget = budget or RunBudget()
        self._is_dry_run = is_dry_run

    def run(
        self,
        investigation_id: str,
        *,
        thread_id: str,
        run_id: str | None = None,
    ) -> MultiAgentRunResult:
        actual_run_id = run_id or f"multi-agent:{uuid4()}"
        tracker = BudgetTracker(self._budget)
        started_at = datetime.now(timezone.utc)
        self._traces.start_run(
            actual_run_id,
            investigation_id,
            self._model_name,
            self._prompt_version,
            self._budget,
            started_at,
            self._is_dry_run,
        )
        try:
            state = self._graph.invoke(
                {"investigation_id": investigation_id},
                config={
                    "configurable": {"thread_id": thread_id},
                    "max_concurrency": 3,
                    "recursion_limit": 20,
                },
            )
            step_index = 0
            for step_name, raw_usage in state.get("model_usage", {}).items():
                step_index = tracker.reserve_step()
                usage = ModelUsage(
                    input_tokens=int(raw_usage["input_tokens"]),
                    output_tokens=int(raw_usage["output_tokens"]),
                    estimated_cost_usd=Decimal(raw_usage["estimated_cost_usd"]),
                )
                tracker.consume_model_usage(usage)
                step_started = datetime.fromisoformat(raw_usage["started_at"])
                step_completed = datetime.fromisoformat(raw_usage["completed_at"])
                self._traces.record_step(
                    StepTrace(
                        step_id=f"{actual_run_id}:step:{step_index}",
                        run_id=actual_run_id,
                        step_index=step_index,
                        step_kind="model",
                        step_name=step_name,
                        status="completed",
                        started_at=step_started,
                        completed_at=step_completed,
                        latency_ms=int(raw_usage["latency_ms"]),
                        input_summary={
                            "investigation_id": investigation_id,
                            "evidence_count": len(state.get("evidence", [])),
                        },
                        output_summary={
                            "hypothesis_count": len(
                                (
                                    state.get("review")
                                    or state.get("synthesis")
                                    or {}
                                ).get("hypotheses", [])
                            ),
                            "attempt_count": int(raw_usage["attempt_count"]),
                        },
                        input_tokens=usage.input_tokens,
                        output_tokens=usage.output_tokens,
                        estimated_cost_usd=usage.estimated_cost_usd,
                    )
                )
            report = (
                DiagnosisReport.model_validate(state["report"])
                if state.get("report")
                else None
            )
            status = "interrupted" if state.get("__interrupt__") else "completed"
            completed_at = datetime.now(timezone.utc)
            self._traces.finish_run(
                actual_run_id,
                status,
                completed_at,
                tracker,
                list(state.get("routed_sources", [])),
                report,
                None,
            )
            return MultiAgentRunResult(
                run_id=actual_run_id,
                status=status,
                state=state,
                input_tokens=tracker.input_tokens,
                output_tokens=tracker.output_tokens,
                estimated_cost_usd=tracker.estimated_cost_usd,
                latency_ms=tracker.elapsed_ms(),
            )
        except Exception as error:
            failed_usage = getattr(error, "usage", None)
            if isinstance(failed_usage, ModelUsage):
                tracker.consume_model_usage(failed_usage)
            self._traces.finish_run(
                actual_run_id,
                "failed",
                datetime.now(timezone.utc),
                tracker,
                [],
                None,
                error,
            )
            raise
