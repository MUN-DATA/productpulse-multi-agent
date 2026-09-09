from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from app.baseline.budget import BudgetTracker, RunBudget
from app.baseline.contracts import ModelUsage
from app.evaluation.direct_llm import DirectLLMSanityModel
from app.models.diagnosis import DiagnosisReport
from app.observability.trace import StepTrace, TraceRepository
from app.repositories.investigation import InvestigationRepository


@dataclass(frozen=True)
class DirectLLMRunResult:
    run_id: str
    report: DiagnosisReport
    used_steps: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: Decimal
    latency_ms: int


class DirectLLMRunner:
    def __init__(
        self,
        investigations: InvestigationRepository,
        model: DirectLLMSanityModel,
        traces: TraceRepository,
        *,
        budget: RunBudget,
        prompt_version: str,
    ) -> None:
        self._investigations = investigations
        self._model = model
        self._traces = traces
        self._budget = budget
        self._prompt_version = prompt_version

    def run(self, investigation_id: str, run_id: str | None = None) -> DirectLLMRunResult:
        task = self._investigations.get(investigation_id)
        actual_run_id = run_id or f"direct-llm:{uuid4()}"
        tracker = BudgetTracker(self._budget)
        started_at = datetime.now(timezone.utc)
        self._traces.start_run(
            actual_run_id,
            investigation_id,
            self._model.model_name,
            self._prompt_version,
            self._budget,
            started_at,
            False,
        )
        try:
            step_index = tracker.reserve_step()
            call_started = datetime.now(timezone.utc)
            result = self._model.diagnose(task)
            tracker.consume_model_usage(result.usage)
            call_completed = datetime.now(timezone.utc)
            self._traces.record_step(
                StepTrace(
                    step_id=f"{actual_run_id}:step:{step_index}",
                    run_id=actual_run_id,
                    step_index=step_index,
                    step_kind="model",
                    step_name="direct_llm_sanity",
                    status="completed",
                    started_at=call_started,
                    completed_at=call_completed,
                    latency_ms=max(
                        0, int((call_completed - call_started).total_seconds() * 1000)
                    ),
                    input_summary={"investigation_id": investigation_id},
                    output_summary={
                        "hypothesis_count": len(result.value.hypotheses),
                        "attempt_count": result.attempt_count,
                    },
                    input_tokens=result.usage.input_tokens,
                    output_tokens=result.usage.output_tokens,
                    estimated_cost_usd=result.usage.estimated_cost_usd,
                )
            )
            self._traces.finish_run(
                actual_run_id,
                "completed",
                datetime.now(timezone.utc),
                tracker,
                [],
                result.value,
                None,
            )
            return DirectLLMRunResult(
                run_id=actual_run_id,
                report=result.value,
                used_steps=tracker.used_steps,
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
