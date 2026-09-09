from __future__ import annotations

from app.config import Settings
from app.release_risk.assessment import ReleaseRiskInput
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.release_risk import ReleaseRiskRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool


class ReleaseRiskSignalBuilder:
    """Validate release-plan fields against runtime evidence without Golden access."""

    def __init__(self, settings: Settings) -> None:
        self._inputs = ReleaseRiskRepository(settings)
        self._behavior = BehaviorTool(BehaviorRepository(settings))
        self._feedback = FeedbackTool(FeedbackRepository(settings))
        self._change_repository = ChangeRepository(settings)
        self._changes = ChangeTool(self._change_repository)

    def build(self, investigation_id: str) -> ReleaseRiskInput:
        row = self._inputs.get(investigation_id)
        available = {
            "behavior": {item.evidence_id for item in self._behavior.investigate(investigation_id)},
            "feedback": {item.evidence_id for item in self._feedback.investigate(investigation_id)},
            "change": {item.evidence_id for item in self._changes.investigate(investigation_id)},
        }
        for source in ("behavior", "feedback", "change"):
            required = set(row[f"{source}_evidence_ids"])
            missing = required - available[source]
            if missing:
                raise ValueError(
                    f"Release input references unavailable {source}: {sorted(missing)}"
                )
        change_rows = self._change_repository.list_for_investigation(investigation_id)
        selected = [item for item in change_rows if item["change_id"] in row["change_evidence_ids"]]
        rollback_available = bool(selected) and all(item["rollback_available"] for item in selected)
        return ReleaseRiskInput(
            release_candidate_id=row["release_candidate_id"],
            target_metrics=list(row["target_metrics"]),
            guardrail_metrics=list(row["guardrail_metrics"]),
            monitoring_signals=list(row["monitoring_signals"]),
            rollback_conditions=list(row["rollback_conditions"]),
            rollout_percentage=row["rollout_percentage"],
            rollback_available=rollback_available,
            unresolved_blocking_risks=list(row["unresolved_blocking_risks"]),
            behavior_evidence_ids=list(row["behavior_evidence_ids"]),
            feedback_evidence_ids=list(row["feedback_evidence_ids"]),
            change_evidence_ids=list(row["change_evidence_ids"]),
        )
