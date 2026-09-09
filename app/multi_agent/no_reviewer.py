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
from app.models.diagnosis import (
    DiagnosisReport,
    RootCauseHypothesis,
    ScopeDimension,
    StrictModel,
    ValidationPlan,
)
from app.models.evidence import EvidenceEnvelope
from app.models.investigation import InvestigationTask
from app.multi_agent.approval_policy import decide_approval
from app.multi_agent.contracts import InvestigationGraphState

NO_REVIEWER_PROMPT_VERSION = "multi-agent-no-reviewer-v0.1"


class NoReviewerSynthesis(StrictModel):
    anomaly_summary: str = Field(min_length=1)
    affected_scope: List[ScopeDimension]
    hypotheses: List[RootCauseHypothesis] = Field(min_length=1, max_length=3)
    known_facts: List[str]
    unknowns: List[str]
    validation_plan: ValidationPlan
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
                "claim confirmed causality. Set action_ready=false when the available "
                "evidence is insufficient for the requested draft action. You have no "
                "additional retrieval step. Return only the requested schema."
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
    synthesis: Dict[str, Any]
    report: Dict[str, Any]
    approval: Dict[str, Any]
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
        completed_at = datetime.now(timezone.utc)
        usage = call.usage
        return {
            "synthesis": call.value.model_dump(mode="json"),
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
        return {"report": report.model_dump(mode="json")}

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
