from __future__ import annotations

from collections import Counter
from enum import Enum
from pathlib import Path
from typing import List

from pydantic import Field, model_validator

from app.models.diagnosis import StrictModel


class EvaluationLayer(str, Enum):
    diagnosis_quality = "diagnosis_quality"
    engineering_reliability = "engineering_reliability"


class ExecutionMode(str, Enum):
    paid_model = "paid_model"
    deterministic_fault = "deterministic_fault"


class CaseStatus(str, Enum):
    planned = "Planned"
    verified = "Verified"


class Phase5CaseEntry(StrictModel):
    case_id: str = Field(pattern=r"^PP-[GR]-\d{3}$")
    case_version: str = Field(min_length=1)
    title: str = Field(min_length=1)
    layer: EvaluationLayer
    scenario_family: str = Field(min_length=1)
    variation_axis: str = Field(min_length=1)
    execution_mode: ExecutionMode
    status: CaseStatus
    truth_frozen: bool
    data_snapshot_version: str | None = None
    included_in_quality_denominator: bool = False
    verification_refs: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def enforce_layer_and_readiness(self) -> "Phase5CaseEntry":
        if self.layer == EvaluationLayer.engineering_reliability:
            if self.execution_mode != ExecutionMode.deterministic_fault:
                raise ValueError("engineering reliability cases must use deterministic faults")
            if self.included_in_quality_denominator:
                raise ValueError("engineering cases cannot enter the diagnosis quality denominator")
        elif self.execution_mode != ExecutionMode.paid_model:
            raise ValueError("diagnosis quality cases use the frozen model protocol")

        if self.status == CaseStatus.verified:
            if not self.truth_frozen or not self.data_snapshot_version:
                raise ValueError("verified cases require frozen truth and a data snapshot")
            if (
                self.layer == EvaluationLayer.engineering_reliability
                and not self.verification_refs
            ):
                raise ValueError("verified engineering cases require test references")
        if self.included_in_quality_denominator:
            if self.layer != EvaluationLayer.diagnosis_quality:
                raise ValueError("only diagnosis quality cases enter the quality denominator")
            if self.status != CaseStatus.verified:
                raise ValueError("planned cases cannot enter the quality denominator")
        return self


class Phase5SuiteManifest(StrictModel):
    suite_id: str = Field(min_length=1)
    suite_version: str = Field(min_length=1)
    synthetic_data_only: bool
    target_min_cases: int = Field(ge=30)
    target_max_cases: int = Field(le=50)
    cases: List[Phase5CaseEntry]

    @model_validator(mode="after")
    def enforce_suite_contract(self) -> "Phase5SuiteManifest":
        if not self.synthetic_data_only:
            raise ValueError("Phase 5 suite must be explicitly synthetic")
        if self.target_min_cases > self.target_max_cases:
            raise ValueError("suite target range is invalid")
        if not self.target_min_cases <= len(self.cases) <= self.target_max_cases:
            raise ValueError("suite catalog must contain 30 to 50 cases")
        identities = [(item.case_id, item.case_version) for item in self.cases]
        duplicates = [key for key, count in Counter(identities).items() if count > 1]
        if duplicates:
            raise ValueError(f"duplicate case identities: {duplicates}")
        return self

    @property
    def verified_quality_cases(self) -> List[Phase5CaseEntry]:
        return [
            item
            for item in self.cases
            if item.included_in_quality_denominator
        ]

    def summary(self) -> dict[str, int]:
        return {
            "catalog_total": len(self.cases),
            "diagnosis_quality_total": sum(
                item.layer == EvaluationLayer.diagnosis_quality for item in self.cases
            ),
            "engineering_reliability_total": sum(
                item.layer == EvaluationLayer.engineering_reliability
                for item in self.cases
            ),
            "verified_quality_ready": len(self.verified_quality_cases),
            "verified_engineering_ready": sum(
                item.layer == EvaluationLayer.engineering_reliability
                and item.status == CaseStatus.verified
                for item in self.cases
            ),
            "planned": sum(item.status == CaseStatus.planned for item in self.cases),
        }

    def assert_verified_quality_run(
        self,
        case_ids: List[str],
        data_snapshot_versions: dict[str, str],
    ) -> None:
        expected_ids = [item.case_id for item in self.verified_quality_cases]
        if case_ids != expected_ids:
            raise ValueError(
                "evaluation run must use exactly the verified quality cases; "
                f"expected={expected_ids}, actual={case_ids}"
            )
        expected_snapshots = {
            item.case_id: item.data_snapshot_version
            for item in self.verified_quality_cases
        }
        if data_snapshot_versions != expected_snapshots:
            raise ValueError("evaluation run does not match frozen suite snapshots")


def load_phase5_suite(path: Path) -> Phase5SuiteManifest:
    if path.suffix != ".json":
        raise ValueError("Phase 5 suite manifest must be JSON")
    return Phase5SuiteManifest.model_validate_json(path.read_text(encoding="utf-8"))
