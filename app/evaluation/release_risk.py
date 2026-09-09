from __future__ import annotations

from dataclasses import dataclass

from psycopg.rows import dict_row

from app.config import Settings
from app.db import evaluation_connection
from app.release_risk.assessment import ReleaseReadiness, ReleaseRiskAssessment


@dataclass(frozen=True)
class GoldenReleaseRiskSpec:
    case_id: str
    investigation_id: str
    expected_readiness: ReleaseReadiness
    expected_hitl: bool
    required_failed_checks: list[str]
    data_snapshot_version: str


@dataclass(frozen=True)
class ReleaseRiskGateResult:
    case_id: str
    passed: bool
    readiness_match: bool
    hitl_match: bool
    failed_checks_match: bool


class GoldenReleaseRiskRepository:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def list_all(self) -> list[GoldenReleaseRiskSpec]:
        with evaluation_connection(self._settings) as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT case_id, investigation_id, expected_readiness, expected_hitl,
                           required_failed_checks, data_snapshot_version
                    FROM evaluation.golden_release_risk_cases ORDER BY case_id
                    """
                )
                rows = cursor.fetchall()
        return [
            GoldenReleaseRiskSpec(
                case_id=row["case_id"],
                investigation_id=row["investigation_id"],
                expected_readiness=ReleaseReadiness(row["expected_readiness"]),
                expected_hitl=row["expected_hitl"],
                required_failed_checks=list(row["required_failed_checks"]),
                data_snapshot_version=row["data_snapshot_version"],
            )
            for row in rows
        ]


def score_release_risk_gate(
    spec: GoldenReleaseRiskSpec,
    assessment: ReleaseRiskAssessment,
) -> ReleaseRiskGateResult:
    failed = {item.check_id for item in assessment.checks if not item.passed}
    checks_match = set(spec.required_failed_checks).issubset(failed)
    readiness_match = assessment.readiness == spec.expected_readiness
    hitl_match = assessment.requires_human_approval == spec.expected_hitl
    return ReleaseRiskGateResult(
        case_id=spec.case_id,
        passed=readiness_match and hitl_match and checks_match,
        readiness_match=readiness_match,
        hitl_match=hitl_match,
        failed_checks_match=checks_match,
    )
