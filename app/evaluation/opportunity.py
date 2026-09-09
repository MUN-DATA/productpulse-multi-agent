from __future__ import annotations

from dataclasses import dataclass
from typing import List

from psycopg.rows import dict_row

from app.config import Settings
from app.db import evaluation_connection
from app.opportunity.scoring import OpportunityAssessment, OpportunityDisposition


@dataclass(frozen=True)
class GoldenOpportunitySpec:
    case_id: str
    investigation_id: str
    expected_top_candidate_id: str | None
    expected_disposition: OpportunityDisposition
    expected_hitl: bool
    data_snapshot_version: str


@dataclass(frozen=True)
class OpportunityGateResult:
    case_id: str
    passed: bool
    top_candidate_match: bool
    disposition_match: bool
    hitl_match: bool


class GoldenOpportunityRepository:
    """Evaluator-only reader; runtime code cannot access this truth."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def list_all(self) -> List[GoldenOpportunitySpec]:
        with evaluation_connection(self._settings) as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT case_id, investigation_id, expected_top_candidate_id,
                           expected_disposition, expected_hitl, data_snapshot_version
                    FROM evaluation.golden_opportunity_cases
                    ORDER BY case_id
                    """
                )
                rows = cursor.fetchall()
        return [
            GoldenOpportunitySpec(
                case_id=row["case_id"],
                investigation_id=row["investigation_id"],
                expected_top_candidate_id=row["expected_top_candidate_id"],
                expected_disposition=OpportunityDisposition(row["expected_disposition"]),
                expected_hitl=row["expected_hitl"],
                data_snapshot_version=row["data_snapshot_version"],
            )
            for row in rows
        ]


def score_opportunity_gate(
    spec: GoldenOpportunitySpec,
    assessment: OpportunityAssessment,
) -> OpportunityGateResult:
    top = assessment.ranked_candidates[0]
    top_match = top.candidate_id == spec.expected_top_candidate_id
    disposition_match = top.disposition == spec.expected_disposition
    hitl_match = assessment.requires_human_approval == spec.expected_hitl
    return OpportunityGateResult(
        case_id=spec.case_id,
        passed=top_match and disposition_match and hitl_match,
        top_candidate_match=top_match,
        disposition_match=disposition_match,
        hitl_match=hitl_match,
    )
