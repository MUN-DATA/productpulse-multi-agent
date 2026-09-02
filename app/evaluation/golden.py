from __future__ import annotations

from dataclasses import dataclass
from typing import List

from psycopg.rows import dict_row

from app.config import Settings
from app.db import evaluation_connection
from app.models.evidence import SourceType


@dataclass(frozen=True)
class GoldenScoringSpec:
    case_id: str
    case_version: str
    investigation_id: str
    required_sources: List[SourceType]
    optional_sources: List[SourceType]
    forbidden_sources: List[SourceType]
    required_evidence_ids: List[str]
    expected_hitl: bool
    data_snapshot_version: str


class GoldenScoringRepository:
    """Read Golden scoring fields through the evaluator-only database role."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get_for_investigation(self, investigation_id: str) -> GoldenScoringSpec:
        with evaluation_connection(self._settings) as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT
                        case_id, case_version, investigation_id,
                        required_sources, optional_sources, forbidden_sources,
                        expected_hitl, data_snapshot_version
                    FROM evaluation.golden_cases
                    WHERE investigation_id = %s
                    """,
                    (investigation_id,),
                )
                case = cursor.fetchone()
                if case is None:
                    raise KeyError(f"Golden Case not found: {investigation_id}")
                cursor.execute(
                    """
                    SELECT expected_evidence_id
                    FROM evaluation.golden_expected_evidence
                    WHERE case_id = %s
                      AND case_version = %s
                      AND evidence_role = 'required'
                    ORDER BY expected_evidence_id
                    """,
                    (case["case_id"], case["case_version"]),
                )
                required_evidence_ids = [
                    row["expected_evidence_id"] for row in cursor.fetchall()
                ]

        return GoldenScoringSpec(
            case_id=case["case_id"],
            case_version=case["case_version"],
            investigation_id=case["investigation_id"],
            required_sources=[SourceType(value) for value in case["required_sources"]],
            optional_sources=[SourceType(value) for value in case["optional_sources"]],
            forbidden_sources=[SourceType(value) for value in case["forbidden_sources"]],
            required_evidence_ids=required_evidence_ids,
            expected_hitl=case["expected_hitl"],
            data_snapshot_version=case["data_snapshot_version"],
        )
