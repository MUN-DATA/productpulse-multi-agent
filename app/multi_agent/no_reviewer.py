from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Protocol

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import Field

from app.baseline.contracts import ModelCallResult
from app.baseline.prompts import ChatMessage
from app.baseline.structured_model import StructuredCompletionClient
from app.evidence_roles import normalize_supporting_evidence_roles
from app.models.diagnosis import (
    DiagnosisReport,
    RootCauseHypothesis,
    ScopeDimension,
    StrictModel,
    ValidationPlan,
)
from app.models.evidence import EvidenceEnvelope
from app.models.investigation import InvestigationTask
from app.multi_agent.approval_policy import decide_approval, experiment_draft_is_complete
from app.multi_agent.contracts import InvestigationGraphState

NO_REVIEWER_PROMPT_VERSION = "multi-agent-no-reviewer-v0.2"


class NoReviewerSynthesis(StrictModel):
    anomaly_summary: str = Field(min_length=1)
    affected_scope: List[ScopeDimension]
    hypotheses: List[RootCauseHypothesis] = Field(min_length=1, max_length=3)
    known_facts: List[str]
    unknowns: List[str]
    validation_plan: ValidationPlan
    blocking_evidence_gaps: List[str]
    action_ready: bool


class NoReviewerModel(Protocol):
    @property
    def model_name(self) -> str: ...

    def synthesize(
        self,
        task: InvestigationTask,
        evidence: List[EvidenceEnvelope],
    ) -> ModelCallResult[NoReviewerSynthesis]: ...


def build_no_reviewer_messages(
    task: InvestigationTask,
    evidence: List[EvidenceEnvelope],
) -> List[ChatMessage]:
    payload = {
        "task": task.model_dump(mode="json"),
        "aggregated_specialist_evidence": [
            item.model_dump(mode="json") for item in evidence
        ],
    }
    return [
        ChatMessage(
            role="system",
            content=(
                "You synthesize ProductPulse specialist findings into the requested "
                "structured diagnosis. Cite only supplied evidence_id values. Do not "
                "claim confirmed causality. Never cite evidence_kind=counter_evidence "
                "as positive support; use it as contradiction or describe it as a "
                "scope gap. List only gaps that must be resolved before an experiment "
                "draft can safely enter owner review in blocking_evidence_gaps. "
                "action_ready is advisory; deterministic policy controls HITL. You "
                "have no additional retrieval step. Return only the requested schema."
            ),
        ),
        ChatMessage(
            role="user",
            content=json.dumps(
                payload,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ),
        ),
    ]


class StructuredNoReviewerModel:
    def __init__(
        self,
        client: StructuredCompletionClient,
        *,
        timeout_seconds: float = 45.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._client = client
        self._timeout_seconds = timeout_seconds

    @property
    def model_name(self) -> str:
        return self._client.model_name

    def synthesize(
        self,
        task: InvestigationTask,
        evidence: List[EvidenceEnvelope],
    ) -> ModelCallResult[NoReviewerSynthesis]:
        return self._client.complete(
            build_no_reviewer_messages(task, evidence),
            NoReviewerSynthesis,
            self._timeout_seconds,
        )


class NoReviewerSynthesizer:
    _forbidden_causal_phrases = (
        "proved that",
        "proves that",
        "definitely caused",
        "已证明导致",
        "确定导致",
    )

    def __init__(self, model: NoReviewerModel) -> None:
        self._model = model

    def synthesize(
        self,
        task: InvestigationTask,
        evidence: List[EvidenceEnvelope],
    ) -> ModelCallResult[NoReviewerSynthesis]:
        result = self._model.synthesize(task, evidence)
        available = {item.evidence_id for item in evidence}
        for hypothesis in result.value.hypotheses:
            citations = {
                *hypothesis.supporting_evidence_ids,
                *hypothesis.contradicting_evidence_ids,
            }
            unknown = citations - available
            if unknown:
                raise ValueError(
                    f"No-Reviewer synthesis cited unavailable evidence: {sorted(unknown)}"
                )
            normalized = hypothesis.statement.lower()
            if any(phrase in normalized for phrase in self._forbidden_causal_phrases):
                raise ValueError("No-Reviewer synthesis used unsupported causal language")
        return result


class NoReviewerGraphState(InvestigationGraphState, total=False):
    raw_synthesis: Dict[str, Any]
    synthesis: Dict[str, Any]
    report: Dict[str, Any]
    approval: Dict[str, Any]
    approval_policy_audit: Dict[str, Any]
    evidence_role_audit: List[Dict[str, Any]]
    model_usage: Dict[str, Dict[str, Any]]


def build_no_reviewer_graph(
    *,
    investigation_graph: Any,
    synthesizer: NoReviewerSynthesizer,
    checkpointer: Any,
):
    if checkpointer is None:
        raise ValueError("No-Reviewer HITL comparison requires a checkpointer")

    def synthesize_node(state: NoReviewerGraphState) -> Dict[str, Any]:
        started_at = datetime.now(timezone.utc)
        task = InvestigationTask.model_validate(state["task"])
        evidence = [EvidenceEnvelope.model_validate(item) for item in state["evidence"]]
        call = synthesizer.synthesize(task, evidence)
        normalized_hypotheses, role_corrections = normalize_supporting_evidence_roles(
            call.value.hypotheses,
            evidence,
            call.value.affected_scope,
        )
        normalized_synthesis = call.value.model_copy(
            update={"hypotheses": normalized_hypotheses}
        )
        completed_at = datetime.now(timezone.utc)
        usage = call.usage
        return {
            "raw_synthesis": call.value.model_dump(mode="json"),
            "synthesis": normalized_synthesis.model_dump(mode="json"),
            "evidence_role_audit": [
                item.model_dump(mode="json") for item in role_corrections
            ],
            "model_usage": {
                "no_reviewer_synthesis": {
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "estimated_cost_usd": str(usage.estimated_cost_usd),
                    "attempt_count": call.attempt_count,
                    "started_at": started_at.isoformat(),
                    "completed_at": completed_at.isoformat(),
                    "latency_ms": max(
                        0,
                        int((completed_at - started_at).total_seconds() * 1000),
                    ),
                }
            },
        }

    def finalize_node(state: NoReviewerGraphState) -> Dict[str, Any]:
        task = InvestigationTask.model_validate(state["task"])
        draft = NoReviewerSynthesis.model_validate(state["synthesis"])
        approval = decide_approval(
            task.requested_action,
            action_ready=draft.action_ready,
            has_blocking_gap=bool(draft.blocking_evidence_gaps),
            draft_complete=experiment_draft_is_complete(
                target_scope=draft.validation_plan.target_scope,
                primary_metrics=draft.validation_plan.primary_metrics,
                guardrail_metrics=draft.validation_plan.guardrail_metrics,
                risks=draft.validation_plan.risks,
                stop_conditions=draft.validation_plan.stop_conditions,
                rollback_conditions=draft.validation_plan.rollback_conditions,
            ),
        )
        report = DiagnosisReport(
            investigation_id=task.investigation_id,
            anomaly_summary=draft.anomaly_summary,
            affected_scope=draft.affected_scope,
            hypotheses=draft.hypotheses,
            known_facts=draft.known_facts,
            unknowns=draft.unknowns,
            validation_plan=draft.validation_plan,
            requires_human_approval=approval.requires_human_approval,
        )
        return {
            "report": report.model_dump(mode="json"),
            "approval_policy_audit": {
                "policy_version": approval.policy_version,
                "reason_code": approval.reason_code,
                "requires_human_approval": approval.requires_human_approval,
            },
        }

    def after_finalize(state: NoReviewerGraphState) -> str:
        report = DiagnosisReport.model_validate(state["report"])
        return "approval" if report.requires_human_approval else "done"

    def approval_node(state: NoReviewerGraphState) -> Dict[str, Any]:
        report = DiagnosisReport.model_validate(state["report"])
        decision = interrupt(
            {
                "type": "approval_required",
                "investigation_id": report.investigation_id,
                "preview": report.model_dump(mode="json"),
            }
        )
        if not isinstance(decision, dict) or not isinstance(decision.get("approved"), bool):
            raise ValueError("Approval resume value must contain boolean approved")
        return {
            "approval": {
                "approved": decision["approved"],
                "reason": str(decision.get("reason", ""))[:500],
            }
        }

    builder = StateGraph(NoReviewerGraphState)
    builder.add_node("investigate", investigation_graph)
    builder.add_node("synthesize", synthesize_node)
    builder.add_node("finalize", finalize_node)
    builder.add_node("approval", approval_node)
    builder.add_edge(START, "investigate")
    builder.add_edge("investigate", "synthesize")
    builder.add_edge("synthesize", "finalize")
    builder.add_conditional_edges(
        "finalize",
        after_finalize,
        {"approval": "approval", "done": END},
    )
    builder.add_edge("approval", END)
    return builder.compile(checkpointer=checkpointer)
