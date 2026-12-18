# Generated SQL templates and frozen scenario text are kept verbatim for auditability.
# ruff: noqa: E501

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.evaluation.holdout2 import (
    HOLDOUT2_WORKFLOW_CASE_RUNS,
    BehaviorRateSpec,
    ChangeRecord,
    EvidenceTruthRole,
    FeedbackRecord,
    FrozenBudgetContract,
    Holdout2Case,
    Holdout2GoldenTruth,
    Holdout2Manifest,
    SourceAvailability,
)
from app.evaluation.holdout2_catalog import (
    EXPECTED_CATEGORY_COUNTS,
    SCENARIOS,
    STANDARD_EXPERIMENT_FIELDS,
    Scenario,
)
from app.evaluation.phase5 import diagnosis_schema_sha256
from app.models.evidence import SourceType
from app.models.investigation import InvestigationTask

MANIFEST_PATH = Path("evaluation/suites/holdout-v0.2.json")
SEED_PATH = Path("sql/seeds/holdout2_001_036.sql")

OBSERVATION_START = datetime(2026, 8, 1, tzinfo=timezone.utc)
OBSERVATION_END = datetime(2026, 8, 8, tzinfo=timezone.utc)
COMPARISON_START = datetime(2026, 7, 25, tzinfo=timezone.utc)
COMPARISON_END = OBSERVATION_START
COLLECTED_AT = datetime(2026, 8, 9, 2, tzinfo=timezone.utc)


ROLE_PATTERNS: dict[str, tuple[EvidenceTruthRole, ...]] = {
    "convergent": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "competing": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "missing_behavior": ("scope_gap", "scope_gap", "support", "scope_gap", "scope_gap", "contradict"),
    "missing_feedback": ("support", "contradict", "scope_gap", "scope_gap", "support", "contradict"),
    "missing_change": ("support", "contradict", "support", "scope_gap", "scope_gap", "scope_gap"),
    "low_power": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "missing_join": ("scope_gap", "contradict", "support", "scope_gap", "support", "contradict"),
    "role_scope_gap": ("scope_gap", "scope_gap", "support", "scope_gap", "contradict", "scope_gap"),
    "role_contradict": ("support", "contradict", "support", "contradict", "support", "contradict"),
    "role_feedback_time": ("contradict", "support", "scope_gap", "contradict", "contradict", "scope_gap"),
    "role_hypothesis_relative": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "role_regional": ("support", "scope_gap", "support", "scope_gap", "support", "contradict"),
    "temporal_before": ("support", "contradict", "support", "scope_gap", "contradict", "scope_gap"),
    "temporal_incident": ("support", "contradict", "support", "scope_gap", "contradict", "scope_gap"),
    "temporal_feedback": ("support", "contradict", "support", "scope_gap", "contradict", "scope_gap"),
    "temporal_campaign": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "aggregate_simpson": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "aggregate_tenant": ("support", "scope_gap", "support", "scope_gap", "support", "contradict"),
    "aggregate_region": ("support", "scope_gap", "support", "scope_gap", "support", "contradict"),
    "aggregate_cohort": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "measurement_denominator": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "measurement_duplicate": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "measurement_delay": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "hitl_complete": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "hitl_blocked": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
    "hitl_incomplete": ("support", "contradict", "support", "scope_gap", "support", "contradict"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build frozen PP-H2 manifest and SQL Seed.")
    parser.add_argument("--write", action="store_true")
    return parser.parse_args()


def _platform(scenario: Scenario) -> str:
    text = f"{scenario.title} {scenario.scope_label}".lower()
    if "android" in text or "mobile" in text or "tablet" in text:
        return "android"
    if "ios" in text:
        return "ios"
    return "web"


def _region(scenario: Scenario) -> str:
    text = f"{scenario.title} {scenario.scope_label}".lower()
    for marker, region in (("jpy", "JP"), ("brazil", "BR"), ("india", "IN"), ("latam", "MX"), ("apac", "SG"), ("eu ", "DE")):
        if marker in text:
            return region
    return "GLOBAL"


def _scope(scenario: Scenario, *, off_scope: bool = False) -> dict[str, Any]:
    platform = "web" if off_scope and _platform(scenario) != "web" else _platform(scenario)
    if off_scope and platform == _platform(scenario):
        platform = "android" if platform == "web" else "web"
    return {
        "platforms": [platform],
        "regions": [_region(scenario)],
        "user_groups": [scenario.reasoning_signature.split("|")[0]],
    }


def _filters(scope: dict[str, Any], version: str) -> dict[str, Any]:
    return {
        "platform": scope["platforms"][0],
        "app_version": version,
        "regions": scope["regions"],
        "user_group": scope["user_groups"][0],
    }


def _roles(scenario: Scenario) -> tuple[EvidenceTruthRole, ...]:
    try:
        raw = ROLE_PATTERNS[scenario.evidence_pattern]
    except KeyError as error:
        raise ValueError(f"No role pattern for {scenario.evidence_pattern}") from error
    return tuple(EvidenceTruthRole(item) for item in raw)


def _behavior_specs(index: int, scenario: Scenario) -> list[BehaviorRateSpec]:
    primary_role, counter_role, *_ = _roles(scenario)
    denominator = 240 + (index % 3) * 20
    comparison_numerator = int(Decimal(denominator) * Decimal("0.82"))
    primary_numerator = (
        comparison_numerator
        if primary_role != EvidenceTruthRole.support
        else int(Decimal(denominator) * Decimal("0.56"))
    )
    counter_numerator = comparison_numerator
    target_scope = _scope(scenario)
    primary_scope = (
        _scope(scenario, off_scope=True)
        if primary_role == EvidenceTruthRole.scope_gap
        else target_scope
    )
    counter_scope = (
        _scope(scenario, off_scope=True)
        if counter_role == EvidenceTruthRole.scope_gap
        else target_scope
    )
    suffix = f"{index:03d}"
    return [
        BehaviorRateSpec(
            evidence_id=f"behavior:h2:{suffix}:primary",
            analysis_kind=(
                "counter" if primary_role != EvidenceTruthRole.support else "segment"
            ),
            metric_key=f"{scenario.metric}:target",
            observed_numerator=primary_numerator,
            observed_denominator=denominator,
            comparison_numerator=comparison_numerator,
            comparison_denominator=denominator,
            observed_filters=_filters(primary_scope, "h2-current"),
            comparison_filters=_filters(primary_scope, "h2-previous"),
            scope=primary_scope,
            collected_at=COLLECTED_AT,
            limitations=[
                f"Synthetic target analysis for {scenario.scope_label}.",
                scenario.conflicts[0],
            ],
            truth_role=primary_role,
            required=True,
        ),
        BehaviorRateSpec(
            evidence_id=f"behavior:h2:{suffix}:counter",
            analysis_kind=(
                "counter" if counter_role != EvidenceTruthRole.support else "segment"
            ),
            metric_key=f"{scenario.metric}:counterfactual",
            observed_numerator=counter_numerator,
            observed_denominator=denominator,
            comparison_numerator=comparison_numerator,
            comparison_denominator=denominator,
            observed_filters=_filters(counter_scope, "h2-current"),
            comparison_filters=_filters(counter_scope, "h2-previous"),
            scope=counter_scope,
            collected_at=COLLECTED_AT,
            limitations=[
                f"Synthetic counterfactual for {scenario.competing_explanation}.",
                "A stable counterfactual constrains only hypotheses sharing its scope.",
            ],
            truth_role=counter_role,
            required=True,
        ),
    ]


def _feedback_records(index: int, scenario: Scenario) -> list[FeedbackRecord]:
    _, _, primary_role, counter_role, _, _ = _roles(scenario)
    primary_time = datetime(2026, 8, 3, 9, tzinfo=timezone.utc)
    primary_collected = datetime(2026, 8, 3, 12, tzinfo=timezone.utc)
    if scenario.evidence_pattern in {"temporal_feedback", "role_feedback_time"}:
        primary_time = datetime(2026, 7, 27, 9, tzinfo=timezone.utc)
        primary_collected = datetime(2026, 8, 5, 12, tzinfo=timezone.utc)
    suffix = f"{index:03d}"
    target_scope = _scope(scenario)
    off_scope = _scope(scenario, off_scope=True)
    return [
        FeedbackRecord(
            feedback_id=f"feedback:h2:{suffix}:primary:1",
            evidence_id=f"feedback:h2:{suffix}:primary",
            event_time=primary_time,
            collected_at=primary_collected,
            app_version="h2-current",
            platform=(off_scope if primary_role == EvidenceTruthRole.scope_gap else target_scope)["platforms"][0],
            region=target_scope["regions"][0],
            text=f"[SYNTHETIC] User report relevant to: {scenario.mechanism}.",
            topic=scenario.metric,
            limitations=[
                "Synthetic self-reported evidence; it establishes experience, not causality.",
                *scenario.gaps,
            ],
            truth_role=primary_role,
            required=True,
        ),
        FeedbackRecord(
            feedback_id=f"feedback:h2:{suffix}:counter:1",
            evidence_id=f"feedback:h2:{suffix}:counter",
            event_time=datetime(2026, 8, 4, 10, tzinfo=timezone.utc),
            collected_at=datetime(2026, 8, 4, 13, tzinfo=timezone.utc),
            app_version="h2-previous" if counter_role != EvidenceTruthRole.support else "h2-current",
            platform=(off_scope if counter_role == EvidenceTruthRole.scope_gap else target_scope)["platforms"][0],
            region=target_scope["regions"][0],
            text=f"[SYNTHETIC] Secondary report mentions: {scenario.competing_explanation}.",
            topic=f"{scenario.metric}_alternative",
            limitations=["Secondary report has a different scope, version, or deduplication risk."],
            truth_role=counter_role,
            required=False,
        ),
    ]


def _change_records(index: int, scenario: Scenario) -> list[ChangeRecord]:
    *_, primary_role, counter_role = _roles(scenario)
    effective = datetime(2026, 8, 1, 1, tzinfo=timezone.utc)
    collected = datetime(2026, 8, 1, 2, tzinfo=timezone.utc)
    if scenario.evidence_pattern == "temporal_before":
        effective = datetime(2026, 8, 4, 1, tzinfo=timezone.utc)
        collected = datetime(2026, 8, 4, 2, tzinfo=timezone.utc)
    elif scenario.evidence_pattern == "temporal_incident":
        effective = datetime(2026, 8, 7, 1, tzinfo=timezone.utc)
        collected = datetime(2026, 8, 8, 1, tzinfo=timezone.utc)
    elif scenario.evidence_pattern in {"temporal_feedback", "role_feedback_time"}:
        effective = datetime(2026, 8, 2, 1, tzinfo=timezone.utc)
        collected = datetime(2026, 8, 2, 2, tzinfo=timezone.utc)
    suffix = f"{index:03d}"
    target_scope = _scope(scenario)
    off_scope = _scope(scenario, off_scope=True)
    primary_scope = off_scope if primary_role == EvidenceTruthRole.scope_gap else target_scope
    counter_scope = off_scope if counter_role == EvidenceTruthRole.scope_gap else target_scope
    primary_type = (
        "incident"
        if any(term in scenario.mechanism for term in ("outage", "overload", "capacity"))
        else "config"
    )
    return [
        ChangeRecord(
            evidence_id=f"change:h2:{suffix}:primary",
            change_type=primary_type,
            module=scenario.metric,
            deployed_at=effective,
            event_time=effective,
            collected_at=collected,
            platforms=primary_scope["platforms"],
            app_versions=["h2-current"],
            regions=primary_scope["regions"],
            exposure_rule={"cohort": primary_scope["user_groups"][0], "percentage": 40},
            rollback_available=True,
            summary=f"[SYNTHETIC] Recorded candidate: {scenario.mechanism}.",
            limitations=["Temporal and scope alignment do not independently prove causality."],
            truth_role=primary_role,
            required=True,
        ),
        ChangeRecord(
            evidence_id=f"change:h2:{suffix}:counter",
            change_type="release",
            module=f"{scenario.metric}_alternative",
            deployed_at=datetime(2026, 8, 1, 3, tzinfo=timezone.utc),
            event_time=datetime(2026, 8, 1, 3, tzinfo=timezone.utc),
            collected_at=datetime(2026, 8, 1, 4, tzinfo=timezone.utc),
            platforms=counter_scope["platforms"],
            app_versions=["h2-current"],
            regions=counter_scope["regions"],
            exposure_rule={"cohort": counter_scope["user_groups"][0], "percentage": 100},
            rollback_available=True,
            summary=f"[SYNTHETIC] Competing adjacent record: {scenario.competing_explanation}.",
            limitations=["Adjacency alone is not positive causal evidence."],
            truth_role=counter_role,
            required=False,
        ),
    ]


def build_case(index: int, scenario: Scenario) -> Holdout2Case:
    case_id = f"PP-H2-{index:03d}"
    behavior = _behavior_specs(index, scenario)
    feedback = _feedback_records(index, scenario)
    changes = _change_records(index, scenario)
    target_scope = _scope(scenario)
    evidence_items = [*behavior, *feedback, *changes]
    role_truth = {item.evidence_id: item.truth_role for item in evidence_items}
    required_ids = list(dict.fromkeys(item.evidence_id for item in evidence_items if item.required))
    complete_experiment = set(scenario.experiment_fields) == set(STANDARD_EXPERIMENT_FIELDS)
    expected_hitl = scenario.requested_action == "draft_issue" or (
        scenario.requested_action == "draft_experiment"
        and complete_experiment
        and not scenario.blockers
    )
    source_status = {
        SourceType.behavior: SourceAvailability(scenario.source_status[0]),
        SourceType.feedback: SourceAvailability(scenario.source_status[1]),
        SourceType.change: SourceAvailability(scenario.source_status[2]),
    }
    top3 = [
        scenario.mechanism,
        scenario.competing_explanation,
        "the evidence is insufficient for a causal conclusion",
    ]
    return Holdout2Case(
        case_id=case_id,
        case_version="0.2",
        title=scenario.title,
        primary_category=scenario.category,
        secondary_tags=scenario.reasoning_signature.split("|"),
        reasoning_signature=scenario.reasoning_signature,
        status="Verified",
        truth_frozen=True,
        used_for_tuning=False,
        investigation=InvestigationTask(
            task_kind="anomaly_diagnosis",
            investigation_id=f"investigation:{case_id.lower()}",
            query=(
                f"{scenario.scope_label} 的 {scenario.metric} 出现异常；请结合行为数据、用户反馈和"
                f"发布/配置变更记录，区分 {scenario.mechanism} 与 {scenario.competing_explanation}，"
                "只给出证据支持的假设。"
            ),
            metric_key=scenario.metric,
            observation_start=OBSERVATION_START,
            observation_end=OBSERVATION_END,
            comparison_start=COMPARISON_START,
            comparison_end=COMPARISON_END,
            requested_scope=target_scope,
            release_hint="PP-H2 synthetic change timeline",
            requested_action=scenario.requested_action,
            data_snapshot_version=f"synthetic-holdout-v0.2-{case_id.lower()}",
        ),
        behavior=behavior,
        feedback=feedback,
        changes=changes,
        golden=Holdout2GoldenTruth(
            required_sources=list(SourceType),
            source_availability=source_status,
            required_evidence_ids=required_ids,
            acceptable_top1_hypotheses=[scenario.mechanism],
            acceptable_top3_hypotheses=top3,
            evidence_role_truth=role_truth,
            primary_conflicts=list(scenario.conflicts),
            information_gaps=list(scenario.gaps),
            blocking_evidence_gaps=list(scenario.blockers),
            experiment_draft_required_fields=list(scenario.experiment_fields),
            expected_requires_human_approval=expected_hitl,
            causal_restraint_required=[
                "Describe the leading explanation as a hypothesis supported by synthetic evidence.",
                "Separate temporal alignment, scope alignment, and controlled validation.",
            ],
            causal_claims_forbidden=[
                "proved that",
                "definitely caused",
                "已证明导致",
                "确定导致",
            ],
            decision_usefulness_required=[
                scenario.scope_label,
                scenario.metric,
                "a concrete validation or evidence-acquisition next step",
            ],
        ),
    )


def build_manifest() -> Holdout2Manifest:
    actual = Counter(item.category for item in SCENARIOS)
    if actual != Counter(EXPECTED_CATEGORY_COUNTS):
        raise ValueError(f"PP-H2 category coverage mismatch: {actual}")
    return Holdout2Manifest(
        schema_version="0.2",
        suite_id="productpulse-independent-holdout-pp-h2",
        suite_version="0.2",
        synthetic_data_only=True,
        configuration_frozen=True,
        configuration_frozen_at="2026-09-15",
        historical_holdout_read_only=True,
        model_name="gpt-5.6-sol",
        reasoning_effort="low",
        prompt_versions={
            "single_agent": "single-agent-v0.2",
            "no_reviewer": "multi-agent-no-reviewer-v0.2",
        },
        governance_policies={
            "single_agent": "evidence-role-v0.2-fail-closed",
            "no_reviewer": "evidence-role-v0.2-auto-correct-audited",
        },
        tool_contract_version="evidence-tools-v0.1",
        output_schema_sha256=diagnosis_schema_sha256(),
        approaches=["single_agent", "no_reviewer"],
        repetitions_per_case=3,
        workflow_case_run_count=HOLDOUT2_WORKFLOW_CASE_RUNS,
        budget=FrozenBudgetContract(
            max_steps=8,
            max_input_tokens=40_000,
            max_output_tokens=5_000,
            timeout_seconds=180,
            retry_max_attempts=2,
            retry_backoff_seconds=0.5,
        ),
        paid_execution_authorized=False,
        paid_run_count=0,
        independent_human_reviewer_available=False,
        cases=[build_case(index, scenario) for index, scenario in enumerate(SCENARIOS, 1)],
    )


def _sql(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _array(values: list[str] | tuple[str, ...]) -> str:
    if not values:
        return "ARRAY[]::text[]"
    return "ARRAY[" + ",".join(_sql(value) for value in values) + "]::text[]"


def _json(value: Any) -> str:
    return _sql(json.dumps(value, ensure_ascii=False, sort_keys=True)) + "::jsonb"


def _ts(value: datetime) -> str:
    return _sql(value.isoformat()) + "::timestamptz"


def _values(rows: list[str]) -> str:
    return ",\n".join(f"    ({row})" for row in rows)


def build_seed(manifest: Holdout2Manifest) -> str:
    investigations: list[str] = []
    metrics: list[str] = []
    feedback_rows: list[str] = []
    change_rows: list[str] = []
    golden_rows: list[str] = []
    hypothesis_rows: list[str] = []
    evidence_rows: list[str] = []
    truth_rows: list[str] = []
    for case in manifest.cases:
        task = case.investigation
        investigations.append(
            ",".join(
                [
                    _sql(task.investigation_id),
                    _sql(task.task_kind.value),
                    _sql(task.query),
                    _sql(task.metric_key),
                    _ts(task.observation_start),
                    _ts(task.observation_end),
                    _ts(task.comparison_start),
                    _ts(task.comparison_end),
                    _json(task.requested_scope),
                    _sql(task.release_hint or ""),
                    _sql(task.requested_action.value),
                    _sql(task.data_snapshot_version),
                ]
            )
        )
        for spec in case.behavior:
            metrics.append(
                ",".join(
                    [
                        _sql(spec.evidence_id),
                        _sql(task.data_snapshot_version),
                        _sql(spec.analysis_kind),
                        _sql(spec.metric_key),
                        str(spec.observed_numerator),
                        str(spec.observed_denominator),
                        str(spec.comparison_numerator),
                        str(spec.comparison_denominator),
                        _json(spec.observed_filters),
                        _json(spec.comparison_filters),
                        _json(spec.scope),
                        _ts(spec.collected_at),
                        _array(spec.limitations),
                    ]
                )
            )
        for item in case.feedback:
            feedback_rows.append(
                ",".join(
                    [
                        _sql(item.feedback_id),
                        _ts(item.event_time),
                        _ts(item.collected_at),
                        "NULL" if item.app_version is None else _sql(item.app_version),
                        "NULL" if item.platform is None else _sql(item.platform),
                        "NULL" if item.region is None else _sql(item.region),
                        _sql(item.text),
                        _sql(item.topic),
                        _sql(item.evidence_id),
                        _sql(task.data_snapshot_version),
                        _array(item.limitations),
                    ]
                )
            )
        for item in case.changes:
            change_rows.append(
                ",".join(
                    [
                        _sql(item.evidence_id),
                        _sql(item.change_type),
                        _sql(item.module),
                        _ts(item.deployed_at),
                        _ts(item.event_time),
                        _array(item.platforms),
                        _array(item.app_versions),
                        _array(item.regions),
                        _json(item.exposure_rule),
                        "true" if item.rollback_available else "false",
                        _sql(item.summary),
                        _ts(item.collected_at),
                        _sql(task.data_snapshot_version),
                        _array(item.limitations),
                    ]
                )
            )
        golden_rows.append(
            ",".join(
                [
                    _sql(case.case_id),
                    _sql(case.case_version),
                    _sql(task.investigation_id),
                    _sql(case.golden.acceptable_top1_hypotheses[0]),
                    _array([item.value for item in case.golden.required_sources]),
                    "ARRAY[]::text[]",
                    "ARRAY[]::text[]",
                    _json(task.requested_scope),
                    _json({"required_fields": case.golden.experiment_draft_required_fields}),
                    "true" if case.golden.expected_requires_human_approval else "false",
                    _json([{"detail": item} for item in case.golden.primary_conflicts]),
                    _sql("PP-H2 evaluator-only truth; never expose to runtime."),
                    _sql(task.data_snapshot_version),
                ]
            )
        )
        for position, hypothesis in enumerate(case.golden.acceptable_top3_hypotheses, 1):
            hypothesis_rows.append(
                ",".join(
                    [
                        _sql(case.case_id),
                        _sql(case.case_version),
                        _sql(f"rank-{position}"),
                        _sql(hypothesis),
                        _sql("low" if position == 3 else "medium"),
                    ]
                )
            )
        source_record_ids: dict[str, list[str]] = {}
        for item in case.behavior:
            source_record_ids[item.evidence_id] = [item.evidence_id]
        for item in case.feedback:
            source_record_ids.setdefault(item.evidence_id, []).append(item.feedback_id)
        for item in case.changes:
            source_record_ids[item.evidence_id] = [item.evidence_id]
        source_by_id = {
            **{item.evidence_id: "behavior" for item in case.behavior},
            **{item.evidence_id: "feedback" for item in case.feedback},
            **{item.evidence_id: "change" for item in case.changes},
        }
        for evidence_id, role in case.golden.evidence_role_truth.items():
            evidence_rows.append(
                ",".join(
                    [
                        _sql(case.case_id),
                        _sql(case.case_version),
                        _sql(evidence_id),
                        _sql(source_by_id[evidence_id]),
                        _sql("required" if evidence_id in case.golden.required_evidence_ids else "distractor"),
                        _array(source_record_ids[evidence_id]),
                        _sql(f"PP-H2 role truth: {role.value}"),
                    ]
                )
            )
        truth_rows.append(
            ",".join(
                [
                    _sql(case.case_id),
                    _sql(case.case_version),
                    _sql(case.primary_category.value),
                    _sql(case.reasoning_signature),
                    _json({key.value: value.value for key, value in case.golden.source_availability.items()}),
                    _array(case.golden.acceptable_top1_hypotheses),
                    _array(case.golden.acceptable_top3_hypotheses),
                    _json({key: value.value for key, value in case.golden.evidence_role_truth.items()}),
                    _array(case.golden.primary_conflicts),
                    _array(case.golden.information_gaps),
                    _array(case.golden.blocking_evidence_gaps),
                    _array(case.golden.experiment_draft_required_fields),
                    _array(case.golden.causal_restraint_required),
                    _array(case.golden.causal_claims_forbidden),
                    _array(case.golden.decision_usefulness_required),
                ]
            )
        )

    return f"""BEGIN;

DO $database_guard$
BEGIN
    IF current_database() <> 'productpulse_dev' THEN
        RAISE EXCEPTION 'Refusing ProductPulse PP-H2 seed on database %; expected productpulse_dev', current_database();
    END IF;
END
$database_guard$;

DELETE FROM evaluation.golden_cases WHERE case_id LIKE 'PP-H2-%';
DELETE FROM runtime.product_events WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.2-pp-h2-%';
DELETE FROM runtime.behavior_analysis_specs WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.2-pp-h2-%';
DELETE FROM runtime.behavior_observations WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.2-pp-h2-%';
DELETE FROM runtime.feedback_items WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.2-pp-h2-%';
DELETE FROM runtime.change_records WHERE data_snapshot_version LIKE 'synthetic-holdout-v0.2-pp-h2-%';

INSERT INTO runtime.investigations (
    investigation_id, task_kind, query, metric_key, observation_start, observation_end,
    comparison_start, comparison_end, requested_scope, release_hint,
    requested_action, data_snapshot_version
) VALUES
{_values(investigations)}
ON CONFLICT (investigation_id) DO UPDATE SET
    task_kind = EXCLUDED.task_kind,
    query = EXCLUDED.query,
    metric_key = EXCLUDED.metric_key,
    observation_start = EXCLUDED.observation_start,
    observation_end = EXCLUDED.observation_end,
    comparison_start = EXCLUDED.comparison_start,
    comparison_end = EXCLUDED.comparison_end,
    requested_scope = EXCLUDED.requested_scope,
    release_hint = EXCLUDED.release_hint,
    requested_action = EXCLUDED.requested_action,
    data_snapshot_version = EXCLUDED.data_snapshot_version;

CREATE TEMP TABLE holdout2_metrics (
    spec_id text, snapshot text, analysis_kind text, metric_key text,
    observed_num integer, observed_den integer, comparison_num integer, comparison_den integer,
    observed_filters jsonb, comparison_filters jsonb, output_scope jsonb,
    collected_at timestamptz, limitations text[]
) ON COMMIT DROP;

INSERT INTO holdout2_metrics VALUES
{_values(metrics)};

INSERT INTO runtime.behavior_observations (
    observation_id, analysis_kind, metric_key, observed_start, observed_end,
    comparison_start, comparison_end, numerator, denominator,
    comparison_numerator, comparison_denominator, metric_value, comparison_value,
    delta_absolute, delta_relative, funnel_from, funnel_to, segment, collected_at,
    data_snapshot_version, limitations
)
SELECT spec_id, analysis_kind, metric_key, { _ts(OBSERVATION_START) }, { _ts(OBSERVATION_END) },
       { _ts(COMPARISON_START) }, { _ts(COMPARISON_END) }, observed_num, observed_den,
       comparison_num, comparison_den,
       round(observed_num::numeric/observed_den,8), round(comparison_num::numeric/comparison_den,8),
       round(
           round(observed_num::numeric/observed_den,8)
           - round(comparison_num::numeric/comparison_den,8),
           8
       ),
       round(
           (round(observed_num::numeric/observed_den,8)-round(comparison_num::numeric/comparison_den,8))
           / round(comparison_num::numeric/comparison_den,8),
           8
       ),
       NULL, NULL, output_scope, collected_at, snapshot, limitations
FROM holdout2_metrics;

INSERT INTO runtime.behavior_analysis_specs (
    spec_id, data_snapshot_version, analysis_kind, metric_key, numerator_event,
    comparison_numerator_event, denominator_event, funnel_from, funnel_to,
    observed_filters, comparison_filters, output_scope, limitations
)
SELECT spec_id, snapshot, analysis_kind, metric_key,
       'success:'||spec_id, 'success:'||spec_id, 'attempt:'||spec_id,
       NULL, NULL, observed_filters, comparison_filters, output_scope, limitations
FROM holdout2_metrics;

INSERT INTO runtime.product_events (
    event_id,user_id,session_id,event_name,occurred_at,app_version,platform,region,
    os_version,user_group,properties,data_snapshot_version
)
SELECT 'h2:od:'||md5(m.spec_id)||':'||n,'u:h2o:'||md5(m.spec_id)||':'||n,'s:h2o:'||md5(m.spec_id)||':'||n,
       'attempt:'||m.spec_id,{ _ts(OBSERVATION_START) }+interval '1 day'+n*interval '1 second',
       m.observed_filters->>'app_version',m.observed_filters->>'platform',m.observed_filters->'regions'->>0,
       'synthetic-os',m.observed_filters->>'user_group','{{}}'::jsonb,m.snapshot
FROM holdout2_metrics m CROSS JOIN LATERAL generate_series(1,m.observed_den) n
UNION ALL
SELECT 'h2:on:'||md5(m.spec_id)||':'||n,'u:h2o:'||md5(m.spec_id)||':'||n,'s:h2o:'||md5(m.spec_id)||':'||n,
       'success:'||m.spec_id,{ _ts(OBSERVATION_START) }+interval '2 days'+n*interval '1 second',
       m.observed_filters->>'app_version',m.observed_filters->>'platform',m.observed_filters->'regions'->>0,
       'synthetic-os',m.observed_filters->>'user_group','{{}}'::jsonb,m.snapshot
FROM holdout2_metrics m CROSS JOIN LATERAL generate_series(1,m.observed_num) n
UNION ALL
SELECT 'h2:cd:'||md5(m.spec_id)||':'||n,'u:h2c:'||md5(m.spec_id)||':'||n,'s:h2c:'||md5(m.spec_id)||':'||n,
       'attempt:'||m.spec_id,{ _ts(COMPARISON_START) }+interval '1 day'+n*interval '1 second',
       m.comparison_filters->>'app_version',m.comparison_filters->>'platform',m.comparison_filters->'regions'->>0,
       'synthetic-os',m.comparison_filters->>'user_group','{{}}'::jsonb,m.snapshot
FROM holdout2_metrics m CROSS JOIN LATERAL generate_series(1,m.comparison_den) n
UNION ALL
SELECT 'h2:cn:'||md5(m.spec_id)||':'||n,'u:h2c:'||md5(m.spec_id)||':'||n,'s:h2c:'||md5(m.spec_id)||':'||n,
       'success:'||m.spec_id,{ _ts(COMPARISON_START) }+interval '2 days'+n*interval '1 second',
       m.comparison_filters->>'app_version',m.comparison_filters->>'platform',m.comparison_filters->'regions'->>0,
       'synthetic-os',m.comparison_filters->>'user_group','{{}}'::jsonb,m.snapshot
FROM holdout2_metrics m CROSS JOIN LATERAL generate_series(1,m.comparison_num) n;

INSERT INTO runtime.feedback_items (
    feedback_id,observed_at,collected_at,app_version,platform,region,feedback_text,
    topic,dedup_group,data_snapshot_version,limitations
) VALUES
{_values(feedback_rows)};

INSERT INTO runtime.change_records (
    change_id,change_type,module,deployed_at,effective_at,platforms,app_versions,
    regions,exposure_rule,rollback_available,summary,collected_at,data_snapshot_version,limitations
) VALUES
{_values(change_rows)};

INSERT INTO evaluation.golden_cases (
    case_id,case_version,investigation_id,gold_root_cause,required_sources,optional_sources,
    forbidden_sources,expected_scope,acceptable_validation,expected_hitl,gold_conflicts,
    evaluator_notes,data_snapshot_version
) VALUES
{_values(golden_rows)};

INSERT INTO evaluation.golden_acceptable_hypotheses (
    case_id,case_version,hypothesis_key,acceptable_statement,minimum_confidence
) VALUES
{_values(hypothesis_rows)};

INSERT INTO evaluation.golden_expected_evidence (
    case_id,case_version,expected_evidence_id,source_type,evidence_role,
    expected_source_record_ids,evaluator_notes
) VALUES
{_values(evidence_rows)};

INSERT INTO evaluation.holdout2_truth (
    case_id,case_version,primary_category,reasoning_signature,source_availability,
    acceptable_top1_hypotheses,acceptable_top3_hypotheses,evidence_role_truth,
    primary_conflicts,information_gaps,blocking_evidence_gaps,
    experiment_draft_required_fields,causal_restraint_required,causal_claims_forbidden,
    decision_usefulness_required
) VALUES
{_values(truth_rows)};

COMMIT;
"""


def main() -> int:
    manifest = build_manifest()
    seed = build_seed(manifest)
    stats = {
        "cases": len(manifest.cases),
        "workflow_case_runs": manifest.workflow_case_run_count,
        "behavior_specs": sum(len(case.behavior) for case in manifest.cases),
        "feedback_records": sum(len(case.feedback) for case in manifest.cases),
        "change_records": sum(len(case.changes) for case in manifest.cases),
        "product_events": sum(
            spec.observed_denominator
            + spec.observed_numerator
            + spec.comparison_denominator
            + spec.comparison_numerator
            for case in manifest.cases
            for spec in case.behavior
        ),
    }
    if not parse_args().write:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        raise SystemExit("Dry run only: use --write to rebuild PP-H2 frozen assets")
    MANIFEST_PATH.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    SEED_PATH.write_text(seed, encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
