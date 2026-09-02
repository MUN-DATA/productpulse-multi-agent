from __future__ import annotations

import re

from app.models.evidence import SourceType
from app.models.investigation import InvestigationTask, RequestedAction
from app.multi_agent.contracts import RoutingDecision


class CoordinatorPolicy:
    """Deterministic, task-only routing; Golden truth is never consulted."""

    _feedback_terms = (
        "feedback",
        "comment",
        "review",
        "support",
        "ticket",
        "customer",
        "用户反馈",
        "评论",
        "工单",
        "客服",
    )
    _change_terms = (
        "release",
        "version",
        "deploy",
        "config",
        "rollback",
        "版本",
        "发布",
        "配置",
        "回滚",
    )

    @staticmethod
    def _mentions(query: str, terms: tuple[str, ...]) -> bool:
        return any(
            term in query if not term.isascii() else re.search(rf"\b{re.escape(term)}\b", query)
            for term in terms
        )

    def route(self, task: InvestigationTask) -> RoutingDecision:
        query = task.query.lower()
        sources = [SourceType.behavior]
        reasons = {
            SourceType.behavior: "The supplied anomaly requires deterministic metric evidence."
        }

        needs_change = bool(task.release_hint) or self._mentions(query, self._change_terms)
        if needs_change:
            sources.append(SourceType.change)
            reasons[SourceType.change] = (
                "The task includes a release hint or change-related language."
            )

        needs_feedback = task.requested_action in {
            RequestedAction.draft_issue,
            RequestedAction.draft_experiment,
        } or self._mentions(query, self._feedback_terms)
        if needs_feedback:
            sources.append(SourceType.feedback)
            reasons[SourceType.feedback] = (
                "The task requests an actionable draft or explicitly mentions user reports."
            )

        ordered = [source for source in SourceType if source in sources]
        return RoutingDecision(sources=ordered, reasons=reasons)
