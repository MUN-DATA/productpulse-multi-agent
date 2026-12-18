from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import List
from uuid import uuid4

from app.baseline.budget import BudgetExceededError, BudgetTracker, RunBudget
from app.baseline.contracts import ModelUsage, SingleAgentModel
from app.baseline.tool_registry import ToolRegistry
from app.evidence_roles import assert_no_counter_evidence_support
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import EvidenceEnvelope, SourceType
from app.models.investigation import RequestedAction
from app.observability.trace import StepTrace, TraceRepository
from app.repositories.investigation import InvestigationRepository


@dataclass(frozen=True)
class SingleAgentRunResult:
    run_id: str
    report: DiagnosisReport
    selected_sources: List[SourceType]
    used_steps: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: Decimal
    latency_ms: int
    available_evidence_ids: List[str]
    model_call_count: int


class SingleAgentGovernanceError(ValueError):
    """A model output that was billed and preserved but rejected before publication."""

    def __init__(
        self,
        message: str,
        *,
        report: DiagnosisReport,
        selected_sources: List[SourceType],
        evidence: List[EvidenceEnvelope],
        model_call_count: int,
        input_tokens: int,
        output_tokens: int,
        estimated_cost_usd: Decimal,
    ) -> None:
        super().__init__(message)
        self.report = report
        self.selected_sources = selected_sources
        self.evidence = evidence
        self.model_call_count = model_call_count
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.estimated_cost_usd = estimated_cost_usd


class SingleAgentRunner:
    def __init__(
        self,
        investigation_repository: InvestigationRepository,
        tools: ToolRegistry,
        model: SingleAgentModel,
        traces: TraceRepository,
        budget: RunBudget | None = None,
        prompt_version: str = "single-agent-v0.1",
        is_dry_run: bool = False,
    ) -> None:
        self._investigations = investigation_repository
        self._tools = tools
        self._model = model
        self._traces = traces
        self._budget = budget or RunBudget()
        self._prompt_version = prompt_version
        self._is_dry_run = is_dry_run

    def run(self, investigation_id: str, run_id: str | None = None) -> SingleAgentRunResult:
        task = self._investigations.get(investigation_id)
        actual_run_id = run_id or f"single-agent:{uuid4()}"
        tracker = BudgetTracker(self._budget)
        started_at = datetime.now(timezone.utc)
        selected_sources: List[SourceType] = []
        self._traces.start_run(
            actual_run_id,
            investigation_id,
            self._model.model_name,
            self._prompt_version,
            self._budget,
            started_at,
            self._is_dry_run,
        )

        try:
            selection_step = tracker.reserve_step()
            selection_started = datetime.now(timezone.utc)
            selection = self._model.select_tools(task, self._tools.available_sources)
            tracker.consume_model_usage(selection.usage)
            selected_sources = self._validate_selection(selection.value)
            selection_completed = datetime.now(timezone.utc)
            self._traces.record_step(
                StepTrace(
                    step_id=f"{actual_run_id}:step:{selection_step}",
                    run_id=actual_run_id,
                    step_index=selection_step,
                    step_kind="model",
                    step_name="select_tools",
                    status="completed",
                    started_at=selection_started,
                    completed_at=selection_completed,
                    latency_ms=self._duration_ms(selection_started, selection_completed),
                    input_summary={
                        "investigation_id": investigation_id,
                        "available_sources": [
                            value.value for value in self._tools.available_sources
                        ],
                    },
                    output_summary={
                        "selected_sources": [value.value for value in selected_sources],
                        "attempt_count": selection.attempt_count,
                    },
                    input_tokens=selection.usage.input_tokens,
                    output_tokens=selection.usage.output_tokens,
                    estimated_cost_usd=selection.usage.estimated_cost_usd,
                )
            )

            evidence: List[EvidenceEnvelope] = []
            for source in selected_sources:
                step_index = tracker.reserve_step()
                tool_started = datetime.now(timezone.utc)
                tool_evidence = self._tools.execute(source, investigation_id)
                evidence.extend(tool_evidence)
                tool_completed = datetime.now(timezone.utc)
                self._traces.record_step(
                    StepTrace(
                        step_id=f"{actual_run_id}:step:{step_index}",
                        run_id=actual_run_id,
                        step_index=step_index,
                        step_kind="tool",
                        step_name=f"{source.value}_tool",
                        status="completed",
                        started_at=tool_started,
                        completed_at=tool_completed,
                        latency_ms=self._duration_ms(tool_started, tool_completed),
                        input_summary={"investigation_id": investigation_id},
                        output_summary={
                            "evidence_ids": [item.evidence_id for item in tool_evidence],
                            "evidence_count": len(tool_evidence),
                        },
                    )
                )

            diagnosis_step = tracker.reserve_step()
            diagnosis_started = datetime.now(timezone.utc)
            diagnosis = self._model.diagnose(task, evidence)
            tracker.consume_model_usage(diagnosis.usage)
            try:
                self._validate_report(
                    task.investigation_id,
                    task.requested_action,
                    diagnosis.value,
                    evidence,
                )
            except ValueError as error:
                raise SingleAgentGovernanceError(
                    str(error),
                    report=diagnosis.value,
                    selected_sources=selected_sources,
                    evidence=evidence,
                    model_call_count=selection.attempt_count + diagnosis.attempt_count,
                    input_tokens=tracker.input_tokens,
                    output_tokens=tracker.output_tokens,
                    estimated_cost_usd=tracker.estimated_cost_usd,
                ) from error
            diagnosis_completed = datetime.now(timezone.utc)
            self._traces.record_step(
                StepTrace(
                    step_id=f"{actual_run_id}:step:{diagnosis_step}",
                    run_id=actual_run_id,
                    step_index=diagnosis_step,
                    step_kind="model",
                    step_name="diagnose",
                    status="completed",
                    started_at=diagnosis_started,
                    completed_at=diagnosis_completed,
                    latency_ms=self._duration_ms(diagnosis_started, diagnosis_completed),
                    input_summary={
                        "investigation_id": investigation_id,
                        "evidence_ids": [item.evidence_id for item in evidence],
                    },
                    output_summary={
                        "hypothesis_ids": [
                            item.hypothesis_id for item in diagnosis.value.hypotheses
                        ],
                        "requires_human_approval": diagnosis.value.requires_human_approval,
                        "attempt_count": diagnosis.attempt_count,
                    },
                    input_tokens=diagnosis.usage.input_tokens,
                    output_tokens=diagnosis.usage.output_tokens,
                    estimated_cost_usd=diagnosis.usage.estimated_cost_usd,
                )
            )

            completed_at = datetime.now(timezone.utc)
            self._traces.finish_run(
                actual_run_id,
                "completed",
                completed_at,
                tracker,
                [value.value for value in selected_sources],
                diagnosis.value,
                None,
            )
            return SingleAgentRunResult(
                run_id=actual_run_id,
                report=diagnosis.value,
                selected_sources=selected_sources,
                used_steps=tracker.used_steps,
                input_tokens=tracker.input_tokens,
                output_tokens=tracker.output_tokens,
                estimated_cost_usd=tracker.estimated_cost_usd,
                latency_ms=tracker.elapsed_ms(),
                available_evidence_ids=[item.evidence_id for item in evidence],
                model_call_count=selection.attempt_count + diagnosis.attempt_count,
            )
        except Exception as error:
            failed_usage = getattr(error, "usage", None)
            if isinstance(failed_usage, ModelUsage):
                tracker.consume_model_usage(failed_usage)
            status = "budget_exceeded" if isinstance(error, BudgetExceededError) else "failed"
            self._traces.finish_run(
                actual_run_id,
                status,
                datetime.now(timezone.utc),
                tracker,
                [value.value for value in selected_sources],
                None,
                error,
            )
            raise

    def _validate_selection(self, sources: List[SourceType]) -> List[SourceType]:
        if not sources:
            raise ValueError("Single Agent must select at least one source")
        if len(sources) != len(set(sources)):
            raise ValueError("Single Agent selected duplicate sources")
        unavailable = set(sources) - set(self._tools.available_sources)
        if unavailable:
            raise ValueError(f"Unavailable sources selected: {unavailable}")
        return sources

    @staticmethod
    def _validate_report(
        investigation_id: str,
        requested_action: RequestedAction,
        report: DiagnosisReport,
        evidence: List[EvidenceEnvelope],
    ) -> None:
        if report.investigation_id != investigation_id:
            raise ValueError("Report investigation_id does not match the task")
        available_ids = {item.evidence_id for item in evidence}
        cited_ids = {
            evidence_id
            for hypothesis in report.hypotheses
            for evidence_id in (
                hypothesis.supporting_evidence_ids
                + hypothesis.contradicting_evidence_ids
            )
        }
        missing_ids = cited_ids - available_ids
        if missing_ids:
            raise ValueError(f"Report cited unavailable evidence: {sorted(missing_ids)}")
        if requested_action is RequestedAction.diagnose_only and report.requires_human_approval:
            raise ValueError("diagnose_only cannot require human approval")
        assert_no_counter_evidence_support(report.hypotheses, evidence)

    @staticmethod
    def _duration_ms(started_at: datetime, completed_at: datetime) -> int:
        return max(0, int((completed_at - started_at).total_seconds() * 1000))
