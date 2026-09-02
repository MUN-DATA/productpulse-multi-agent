from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List

from app.models.evidence import EvidenceEnvelope, SourceType
from app.models.investigation import InvestigationTask

PROMPT_VERSION = "single-agent-v0.2"


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


def build_tool_selection_messages(
    task: InvestigationTask,
    available_sources: List[SourceType],
) -> List[ChatMessage]:
    payload = {
        "task": _task_payload(task),
        "available_sources": [source.value for source in available_sources],
    }
    return [
        ChatMessage(
            role="system",
            content=(
                "You are the ProductPulse Single-Agent baseline. Select only the "
                "minimum evidence sources needed for this investigation. Do not call "
                "every source mechanically. You cannot detect new anomalies; the task "
                "already supplies the anomaly. Return only the requested structured schema."
            ),
        ),
        ChatMessage(role="user", content=_json(payload)),
    ]


def build_diagnosis_messages(
    task: InvestigationTask,
    evidence: List[EvidenceEnvelope],
) -> List[ChatMessage]:
    payload = {
        "task": _task_payload(task),
        "evidence": [item.model_dump(mode="json") for item in evidence],
    }
    return [
        ChatMessage(
            role="system",
            content=(
                "You are the ProductPulse Single-Agent baseline. Produce evidence-supported "
                "hypotheses, never confirmed causality. Separate facts, summaries and "
                "inferences; cite only evidence_id values in the supplied evidence. Check "
                "time, population, metric, module and counter-evidence alignment. Preserve "
                "information gaps and avoid high confidence when evidence cannot distinguish "
                "alternatives. diagnose_only must never require approval. draft_issue or "
                "draft_experiment requires approval only when an actionable draft is actually "
                "proposed; an evidence-insufficient read-only result must remain unapproved. "
                "Return only the requested structured schema."
            ),
        ),
        ChatMessage(role="user", content=_json(payload)),
    ]


def _task_payload(task: InvestigationTask) -> Dict[str, Any]:
    return task.model_dump(mode="json")


def _json(value: Dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
