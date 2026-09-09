from __future__ import annotations

from typing import List

from app.config import Settings
from app.opportunity.scoring import OpportunityCandidateInput
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.opportunity import OpportunityRepository
from app.tools.change import ChangeTool


class OpportunitySignalBuilder:
    """Build scoring inputs from traceable runtime rows, never Golden truth."""

    def __init__(self, settings: Settings) -> None:
        self._definitions = OpportunityRepository(settings)
        self._feedback = FeedbackRepository(settings)
        self._behavior = BehaviorRepository(settings)
        self._changes = ChangeTool(ChangeRepository(settings))

    def build(self, investigation_id: str) -> List[OpportunityCandidateInput]:
        definitions = self._definitions.list_for_investigation(investigation_id)
        feedback_rows = self._feedback.list_for_investigation(investigation_id)
        behavior_rows = self._behavior.list_for_investigation(investigation_id)
        behavior_by_id = {row["observation_id"]: row for row in behavior_rows}
        available_behavior = set(behavior_by_id)
        available_changes = {
            item.evidence_id for item in self._changes.investigate(investigation_id)
        }

        output = []
        for definition in definitions:
            feedback_ids = list(definition["feedback_evidence_ids"])
            matched_feedback = [
                row for row in feedback_rows if row["dedup_group"] in feedback_ids
            ]
            if feedback_ids and not matched_feedback:
                raise ValueError(
                    f"Candidate {definition['candidate_id']} references unavailable feedback"
                )
            behavior_ids = list(definition["behavior_evidence_ids"])
            self._require_available(
                definition["candidate_id"], "behavior", behavior_ids, available_behavior
            )
            change_ids = list(definition["change_evidence_ids"])
            self._require_available(
                definition["candidate_id"], "change", change_ids, available_changes
            )

            primary = definition["primary_behavior_evidence_id"]
            if primary is None:
                affected_sessions = 0
                eligible_sessions = definition["eligible_sessions_if_no_behavior"]
                behavior_delta = None
            else:
                row = behavior_by_id[primary]
                eligible_sessions = int(row["denominator"])
                affected_sessions = max(0, eligible_sessions - int(row["numerator"]))
                behavior_delta = row["delta_relative"]

            requesters = {
                row["requester_key"]
                for row in matched_feedback
                if row.get("requester_key")
            }
            output.append(
                OpportunityCandidateInput(
                    candidate_id=definition["candidate_id"],
                    title=definition["title"],
                    problem_statement=definition["problem_statement"],
                    total_feedback_items=len(matched_feedback),
                    unique_requesters=len(requesters),
                    affected_sessions=affected_sessions,
                    eligible_sessions=eligible_sessions,
                    behavior_delta_relative=behavior_delta,
                    feedback_evidence_ids=feedback_ids,
                    behavior_evidence_ids=behavior_ids,
                    change_evidence_ids=change_ids,
                    evidence_gaps=list(definition["evidence_gaps"]),
                )
            )
        return output

    @staticmethod
    def _require_available(
        candidate_id: str,
        source: str,
        required: List[str],
        available: set[str],
    ) -> None:
        missing = set(required) - available
        if missing:
            raise ValueError(
                f"Candidate {candidate_id} references unavailable {source}: {sorted(missing)}"
            )
