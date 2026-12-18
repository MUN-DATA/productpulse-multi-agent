from __future__ import annotations

from pathlib import Path
from typing import List, Literal

from pydantic import Field, model_validator

from app.evaluation.suite import CaseStatus
from app.models.diagnosis import StrictModel
from app.models.investigation import RequestedAction


class HoldoutCaseEntry(StrictModel):
    case_id: str = Field(pattern=r"^PP-H-\d{3}$")
    case_version: str = Field(min_length=1)
    title: str = Field(min_length=1)
    scenario_family: str = Field(min_length=1)
    variation_axis: str = Field(min_length=1)
    requested_action: RequestedAction
    status: CaseStatus
    truth_frozen: bool
    data_snapshot_version: str = Field(min_length=1)
    used_for_tuning: Literal[False] = False

    @model_validator(mode="after")
    def enforce_holdout_state(self) -> "HoldoutCaseEntry":
        if self.status == CaseStatus.verified and not self.truth_frozen:
            raise ValueError("verified holdout cases require frozen truth")
        return self


class HoldoutSuiteManifest(StrictModel):
    suite_id: str = Field(min_length=1)
    suite_version: str = Field(min_length=1)
    synthetic_data_only: Literal[True]
    configuration_frozen: Literal[True]
    configuration_frozen_at: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    prompt_versions: dict[Literal["single_agent", "no_reviewer"], str]
    tool_contract_version: str = Field(min_length=1)
    output_schema_sha256: str = Field(min_length=64, max_length=64)
    approaches: List[Literal["single_agent", "no_reviewer"]]
    repetitions_per_case: int = Field(ge=2, le=5)
    paid_execution_authorized: bool
    paid_run_count: int = Field(ge=0)
    evaluation_result_ref: str | None = None
    independent_human_reviewer_available: bool
    cases: List[HoldoutCaseEntry] = Field(min_length=5, max_length=12)

    @model_validator(mode="after")
    def enforce_independent_protocol(self) -> "HoldoutSuiteManifest":
        if self.approaches != ["single_agent", "no_reviewer"]:
            raise ValueError("holdout must compare Single Agent and No-Reviewer in fixed order")
        if set(self.prompt_versions) != set(self.approaches):
            raise ValueError("every holdout approach requires one frozen prompt version")
        identities = [(case.case_id, case.case_version) for case in self.cases]
        if len(identities) != len(set(identities)):
            raise ValueError("duplicate holdout case identity")
        if self.paid_run_count and not self.paid_execution_authorized:
            raise ValueError("paid holdout runs require explicit authorization")
        if self.paid_run_count and not self.evaluation_result_ref:
            raise ValueError("executed holdout requires an evaluation result reference")
        return self


def load_holdout_suite(path: Path) -> HoldoutSuiteManifest:
    if path.suffix != ".json":
        raise ValueError("Holdout suite manifest must be JSON")
    return HoldoutSuiteManifest.model_validate_json(path.read_text(encoding="utf-8"))
