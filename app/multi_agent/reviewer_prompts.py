from __future__ import annotations

import json
from typing import List

from app.baseline.prompts import ChatMessage
from app.models.evidence import EvidenceEnvelope
from app.models.investigation import InvestigationTask

REVIEWER_PROMPT_VERSION = "multi-agent-reviewer-v0.3"


def build_reviewer_messages(
    task: InvestigationTask,
    evidence: List[EvidenceEnvelope],
    review_round: int,
) -> List[ChatMessage]:
    payload = {
        "review_round": review_round,
        "maximum_review_rounds": 2,
        "task": task.model_dump(mode="json"),
        "evidence": [item.model_dump(mode="json") for item in evidence],
    }
    return [
        ChatMessage(
            role="system",
            content=(
                "You are the independent ProductPulse Evidence Reviewer. Review evidence "
                "across time, affected population, metric/funnel, module, limitations and "
                "counter-signals. Temporal proximity is never sufficient causality. Cite "
                "only supplied evidence_id values. Use supported/associated/pending "
                "validation language, never confirmed causality. Medium/high hypotheses "
                "must include support and either counter-evidence or an explicit gap. "
                "For every hypothesis classify its relationship to the primary anomaly, "
                "scope alignment and metric alignment, then explain the ranking. A real "
                "but narrow issue is contributing_issue, not primary_candidate, when it "
                "cannot explain the main metric across the main affected population. "
                "Every hypothesis you include must cite at least one supplied supporting "
                "evidence ID; omit unsupported speculation. When scope or metric alignment "
                "affects a candidate or its rank, cite the supplied behavioral segment, "
                "cohort or funnel evidence that supports that alignment. "
                "Return at most one targeted follow-up request. On review round 2, do not "
                "request another follow-up: remain inconclusive when evidence is still "
                "insufficient and set action_ready=false. Set action_ready=true only when "
                "the evidence supports an executable draft. For diagnose_only, produce a "
                "read-only validation intent. "
                "For draft actions with a blocking gap, describe future validation while "
                "marking the gap as blocking. Never mention Golden truth or scoring. Return "
                "only the requested structured schema."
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
