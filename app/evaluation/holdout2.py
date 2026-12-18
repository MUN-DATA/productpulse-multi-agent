from __future__ import annotations

import hashlib
import json
from datetime import datetime
from decimal import Decimal
from enum import Enum
from importlib.metadata import distributions
from pathlib import Path
from typing import Any, Dict, List, Literal

from pydantic import Field, model_validator

from app.models.diagnosis import StrictModel
from app.models.evidence import SourceType
from app.models.investigation import InvestigationTask, RequestedAction

HOLDOUT2_CASE_COUNT = 36
HOLDOUT2_APPROACHES = ("single_agent", "no_reviewer")
HOLDOUT2_REPETITIONS = 3
HOLDOUT2_WORKFLOW_CASE_RUNS = HOLDOUT2_CASE_COUNT * len(HOLDOUT2_APPROACHES) * HOLDOUT2_REPETITIONS


class Holdout2Category(str, Enum):
    convergent_multisource = "convergent_multisource"
    competing_hypotheses = "competing_hypotheses"
    insufficient_evidence = "insufficient_evidence"
    evidence_role_boundary = "evidence_role_boundary"
    temporal_noncausal = "temporal_noncausal"
    aggregate_masking = "aggregate_masking"
    measurement_anomaly = "measurement_anomaly"
    experiment_hitl_boundary = "experiment_hitl_boundary"


class EvidenceTruthRole(str, Enum):
    support = "support"
    contradict = "contradict"
    scope_gap = "scope_gap"


class SourceAvailability(str, Enum):
    complete = "complete"
    partial = "partial"
    missing_required_scope = "missing_required_scope"


class BehaviorRateSpec(StrictModel):
    evidence_id: str = Field(pattern=r"^behavior:h2:\d{3}:[a-z0-9_-]+$")
    analysis_kind: Literal[
        "metric", "funnel", "segment", "cohort", "event_count", "downstream", "counter"
    ]
    metric_key: str = Field(min_length=1)
    observed_numerator: int = Field(ge=0)
    observed_denominator: int = Field(gt=0)
    comparison_numerator: int = Field(ge=0)
    comparison_denominator: int = Field(gt=0)
    observed_filters: Dict[str, Any]
    comparison_filters: Dict[str, Any]
    scope: Dict[str, Any]
    collected_at: datetime
    limitations: List[str]
    truth_role: EvidenceTruthRole
    required: bool

    @model_validator(mode="after")
    def validate_rates(self) -> "BehaviorRateSpec":
        if self.observed_numerator > self.observed_denominator:
            raise ValueError("observed numerator cannot exceed denominator")
        if self.comparison_numerator > self.comparison_denominator:
            raise ValueError("comparison numerator cannot exceed denominator")
        if self.analysis_kind == "counter" and self.truth_role == EvidenceTruthRole.support:
            raise ValueError("counter behavior cannot be positive support truth")
        return self


class FeedbackRecord(StrictModel):
    feedback_id: str = Field(pattern=r"^feedback:h2:\d{3}:[a-z0-9_-]+:\d+$")
    evidence_id: str = Field(pattern=r"^feedback:h2:\d{3}:[a-z0-9_-]+$")
    event_time: datetime
    collected_at: datetime
    app_version: str | None
    platform: str | None
    region: str | None
    text: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    limitations: List[str]
    truth_role: EvidenceTruthRole
    required: bool


class ChangeRecord(StrictModel):
    evidence_id: str = Field(pattern=r"^change:h2:\d{3}:[a-z0-9_-]+$")
    change_type: Literal["release", "flag", "config", "incident", "rollback"]
    module: str = Field(min_length=1)
    deployed_at: datetime
    event_time: datetime
    collected_at: datetime
    platforms: List[str]
    app_versions: List[str]
    regions: List[str]
    exposure_rule: Dict[str, Any]
    rollback_available: bool
    summary: str = Field(min_length=1)
    limitations: List[str]
    truth_role: EvidenceTruthRole
    required: bool


class Holdout2GoldenTruth(StrictModel):
    required_sources: List[SourceType]
    source_availability: Dict[SourceType, SourceAvailability]
    required_evidence_ids: List[str] = Field(min_length=1)
    acceptable_top1_hypotheses: List[str] = Field(min_length=1)
    acceptable_top3_hypotheses: List[str] = Field(min_length=1, max_length=3)
    evidence_role_truth: Dict[str, EvidenceTruthRole] = Field(min_length=3)
    primary_conflicts: List[str]
    information_gaps: List[str]
    blocking_evidence_gaps: List[str]
    experiment_draft_required_fields: List[str]
    expected_requires_human_approval: bool
    causal_restraint_required: List[str]
    causal_claims_forbidden: List[str]
    decision_usefulness_required: List[str]


class Holdout2Case(StrictModel):
    case_id: str = Field(pattern=r"^PP-H2-\d{3}$")
    case_version: Literal["0.2"]
    title: str = Field(min_length=1)
    primary_category: Holdout2Category
    secondary_tags: List[str]
    reasoning_signature: str = Field(min_length=1)
    status: Literal["Verified"]
    truth_frozen: Literal[True]
    used_for_tuning: Literal[False]
    investigation: InvestigationTask
    behavior: List[BehaviorRateSpec] = Field(min_length=1)
    feedback: List[FeedbackRecord] = Field(min_length=1)
    changes: List[ChangeRecord] = Field(min_length=1)
    golden: Holdout2GoldenTruth

    @model_validator(mode="after")
    def validate_case_contract(self) -> "Holdout2Case":
        expected_investigation_id = f"investigation:{self.case_id.lower()}"
        expected_snapshot = f"synthetic-holdout-v0.2-{self.case_id.lower()}"
        if self.investigation.investigation_id != expected_investigation_id:
            raise ValueError("case and investigation identities do not match")
        if self.investigation.data_snapshot_version != expected_snapshot:
            raise ValueError("case and snapshot identities do not match")

        role_truth: dict[str, EvidenceTruthRole] = {}
        required_ids: list[str] = []
        for item in [*self.behavior, *self.feedback, *self.changes]:
            previous = role_truth.setdefault(item.evidence_id, item.truth_role)
            if previous != item.truth_role:
                raise ValueError(f"conflicting truth roles for {item.evidence_id}")
            if item.required and item.evidence_id not in required_ids:
                required_ids.append(item.evidence_id)
        if role_truth != self.golden.evidence_role_truth:
            raise ValueError("runtime evidence and Golden role truth differ")
        if set(required_ids) != set(self.golden.required_evidence_ids):
            raise ValueError("runtime evidence and required Golden evidence differ")
        if set(self.golden.source_availability) != set(SourceType):
            raise ValueError("source availability must cover all three sources")
        if set(self.golden.required_sources) != set(SourceType):
            raise ValueError("PP-H2 requires all three routed sources")
        return self


class FrozenBudgetContract(StrictModel):
    max_steps: int = Field(gt=0)
    max_input_tokens: int = Field(gt=0)
    max_output_tokens: int = Field(gt=0)
    timeout_seconds: int = Field(gt=0)
    retry_max_attempts: int = Field(gt=0)
    retry_backoff_seconds: float = Field(ge=0)
    max_cost_usd: Decimal = Field(default=Decimal("0.50"), gt=0)
    provider_timeout_seconds: int = Field(default=75, gt=0)
    provider_max_output_tokens: int = Field(default=2600, gt=0)
    sdk_max_retries: Literal[0] = 0


class Holdout2Manifest(StrictModel):
    schema_version: Literal["0.2"]
    suite_id: Literal["productpulse-independent-holdout-pp-h2"]
    suite_version: Literal["0.2"]
    synthetic_data_only: Literal[True]
    configuration_frozen: Literal[True]
    configuration_frozen_at: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    historical_holdout_read_only: Literal[True]
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    prompt_versions: Dict[Literal["single_agent", "no_reviewer"], str]
    governance_policies: Dict[Literal["single_agent", "no_reviewer"], str]
    tool_contract_version: str = Field(min_length=1)
    output_schema_sha256: str = Field(min_length=64, max_length=64)
    approaches: List[Literal["single_agent", "no_reviewer"]]
    repetitions_per_case: Literal[3]
    workflow_case_run_count: Literal[216]
    budget: FrozenBudgetContract
    paid_execution_authorized: Literal[False]
    paid_run_count: Literal[0]
    independent_human_reviewer_available: bool
    cases: List[Holdout2Case] = Field(min_length=36, max_length=36)

    @model_validator(mode="after")
    def validate_suite_contract(self) -> "Holdout2Manifest":
        if self.approaches != list(HOLDOUT2_APPROACHES):
            raise ValueError("PP-H2 approach order must be Single Agent then No-Reviewer")
        if set(self.prompt_versions) != set(self.approaches):
            raise ValueError("every approach requires one frozen prompt")
        if set(self.governance_policies) != set(self.approaches):
            raise ValueError("every approach requires an explicit governance policy")
        if self.workflow_case_run_count != HOLDOUT2_WORKFLOW_CASE_RUNS:
            raise ValueError("PP-H2 workflow case-run count must equal 36 x 2 x 3")
        case_ids = [case.case_id for case in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("duplicate PP-H2 case identity")
        signatures = [case.reasoning_signature for case in self.cases]
        if len(signatures) != len(set(signatures)):
            raise ValueError("duplicate PP-H2 reasoning signature")
        return self


class FrozenAssetDigests(StrictModel):
    schema_version: Literal["0.2"]
    suite_id: Literal["productpulse-independent-holdout-pp-h2"]
    files_sha256: Dict[str, str]
    python_version: str = ""
    package_versions: Dict[str, str] = Field(default_factory=dict)


def load_holdout2_manifest(path: Path) -> Holdout2Manifest:
    return Holdout2Manifest.model_validate_json(path.read_text(encoding="utf-8"))


def load_holdout2_lock(path: Path) -> FrozenAssetDigests:
    return FrozenAssetDigests.model_validate_json(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def environment_versions() -> dict[str, str]:
    return dict(
        sorted(
            (distribution.metadata["Name"], distribution.version)
            for distribution in distributions()
            if distribution.metadata["Name"]
        )
    )


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def required_action_requires_complete_experiment(action: RequestedAction) -> bool:
    return action == RequestedAction.draft_experiment
