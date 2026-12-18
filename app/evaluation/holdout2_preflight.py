from __future__ import annotations

import json
import platform
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
from pathlib import Path
from typing import Iterable, Literal

from psycopg.rows import dict_row
from pydantic import Field

from app.baseline.openai_client import MODEL_PRICES
from app.config import Settings
from app.db import evaluation_connection, runtime_connection
from app.evaluation.formal_preflight import FORMAL_MODEL, FORMAL_REASONING_EFFORT
from app.evaluation.golden import GoldenScoringRepository
from app.evaluation.holdout2 import (
    FrozenAssetDigests,
    Holdout2Category,
    Holdout2Manifest,
    environment_versions,
    load_holdout2_lock,
    sha256_file,
)
from app.evaluation.holdout2_catalog import EXPECTED_CATEGORY_COUNTS
from app.evaluation.phase5 import diagnosis_schema_sha256
from app.models.diagnosis import StrictModel
from app.models.evidence import SourceType
from app.multi_agent.coordinator import CoordinatorPolicy
from app.repositories.behavior import BehaviorRepository
from app.repositories.change import ChangeRepository
from app.repositories.feedback import FeedbackRepository
from app.repositories.investigation import InvestigationRepository
from app.tools.behavior import BehaviorTool
from app.tools.change import ChangeTool
from app.tools.feedback import FeedbackTool


@dataclass(frozen=True)
class HistoricalUsage:
    single_input_tokens_per_case_run: Decimal = Decimal("1853.0833333333")
    single_output_tokens_per_case_run: Decimal = Decimal("1499.875")
    no_reviewer_input_tokens_per_case_run: Decimal = Decimal("1635.5")
    no_reviewer_output_tokens_per_case_run: Decimal = Decimal("1362.375")
    source: str = "evaluation/results/holdout-v0.1.json (24 runs per approach)"


class LeakageReport(StrictModel):
    reserved_id_count: int = Field(ge=0)
    exact_id_overlaps: list[str]
    normalized_text_duplicates: list[str]
    approximate_title_pairs: list[str]
    near_isomorphic_signature_pairs: list[str]
    passed: bool


class Holdout2CostEstimate(StrictModel):
    price_snapshot_date: str
    model_name: str
    input_per_million_usd: str
    output_per_million_usd: str
    estimated_input_tokens: int
    estimated_output_tokens: int
    empirical_estimated_cost_usd: str
    suggested_single_agent_cap_usd: str
    suggested_no_reviewer_cap_usd: str
    suggested_total_cap_usd: str
    estimation_basis: str


class Holdout2PlanReport(StrictModel):
    suite_id: str
    suite_version: str
    independent_case_count: int
    category_counts: dict[str, int]
    workflow_case_runs: int
    case_runs_per_approach: int
    base_model_calls: int
    retry_bounded_model_call_upper: int
    professional_agent_calls: int
    tool_calls: int
    runtime_event_counts: dict[str, int]
    leakage: LeakageReport
    cost_estimate: Holdout2CostEstimate
    paid_client_created: Literal[False] = False


class Holdout2PreflightReport(Holdout2PlanReport):
    frozen_asset_hashes: dict[str, str]
    frozen_assets_verified: Literal[True] = True


def normalized_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).lower()
    return "".join(character for character in value if character.isalnum())


def _all_long_strings(value: object) -> Iterable[str]:
    if isinstance(value, str) and len(normalized_text(value)) >= 18:
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _all_long_strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _all_long_strings(item)


def _reserved_case_ids(root: Path, current_manifest: Path) -> set[str]:
    pattern = re.compile(r"PP-(?:G|H|O|L|R|DEV)-\d{3}")
    paths = [
        *root.glob("evaluation/suites/*.json"),
        *root.glob("sql/seeds/*.sql"),
        *root.glob("tests/*.py"),
    ]
    reserved: set[str] = set()
    for path in paths:
        if path.resolve() == current_manifest.resolve():
            continue
        reserved.update(pattern.findall(path.read_text(encoding="utf-8")))
    return reserved


def validate_holdout2_leakage(
    manifest: Holdout2Manifest,
    *,
    root: Path = Path("."),
    current_manifest: Path = Path("evaluation/suites/holdout-v0.2.json"),
) -> LeakageReport:
    reserved = _reserved_case_ids(root, current_manifest)
    case_ids = {case.case_id for case in manifest.cases}
    exact_id_overlaps = sorted(case_ids & reserved)

    new_text_rows: list[tuple[str, str]] = []
    for case in manifest.cases:
        new_text_rows.extend(
            (
                (f"{case.case_id}:title", case.title),
                (f"{case.case_id}:query", case.investigation.query),
            )
        )
    normalized_seen: dict[str, str] = {}
    normalized_duplicates: list[str] = []
    for label, value in new_text_rows:
        normalized = normalized_text(value)
        previous = normalized_seen.setdefault(normalized, label)
        if previous != label:
            normalized_duplicates.append(f"{previous} == {label}")

    historical_strings: list[tuple[str, str]] = []
    for path in root.glob("evaluation/suites/*.json"):
        if path.resolve() == current_manifest.resolve():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        historical_strings.extend((str(path), value) for value in _all_long_strings(payload))
    historical_normalized = {normalized_text(value): path for path, value in historical_strings}
    for label, value in new_text_rows:
        match = historical_normalized.get(normalized_text(value))
        if match:
            normalized_duplicates.append(f"{label} duplicates text in {match}")

    approximate_pairs: list[str] = []
    for index, case in enumerate(manifest.cases):
        for other in manifest.cases[index + 1 :]:
            ratio = SequenceMatcher(
                None, normalized_text(case.title), normalized_text(other.title)
            ).ratio()
            if ratio >= 0.84:
                approximate_pairs.append(f"{case.case_id}~{other.case_id}:{ratio:.3f}")
        for source, historical in historical_strings:
            ratio = SequenceMatcher(
                None, normalized_text(case.title), normalized_text(historical)
            ).ratio()
            if ratio >= 0.90:
                approximate_pairs.append(f"{case.case_id}~{source}:{ratio:.3f}")
                break

    signature_pairs: list[str] = []
    signatures = {case.case_id: set(case.reasoning_signature.split("|")) for case in manifest.cases}
    for index, case in enumerate(manifest.cases):
        left = signatures[case.case_id]
        for other in manifest.cases[index + 1 :]:
            right = signatures[other.case_id]
            score = len(left & right) / len(left | right)
            if score >= 0.67:
                signature_pairs.append(f"{case.case_id}~{other.case_id}:{score:.3f}")

    passed = not any((exact_id_overlaps, normalized_duplicates, approximate_pairs, signature_pairs))
    return LeakageReport(
        reserved_id_count=len(reserved),
        exact_id_overlaps=exact_id_overlaps,
        normalized_text_duplicates=sorted(set(normalized_duplicates)),
        approximate_title_pairs=sorted(set(approximate_pairs)),
        near_isomorphic_signature_pairs=sorted(set(signature_pairs)),
        passed=passed,
    )


def assert_frozen_assets(root: Path, lock: FrozenAssetDigests) -> dict[str, str]:
    if lock.python_version != platform.python_version():
        raise RuntimeError("PP-H2 Python environment drift")
    if not lock.package_versions:
        raise RuntimeError("PP-H2 dependency snapshot missing")
    if lock.package_versions != environment_versions():
        raise RuntimeError("PP-H2 dependency environment drift")
    required_execution_files = {
        str(path.relative_to(root))
        for directory in ("app", "scripts")
        for path in (root / directory).rglob("*.py")
    } | {"pyproject.toml"}
    if not required_execution_files <= set(lock.files_sha256):
        raise RuntimeError("PP-H2 executable dependency missing from frozen hashes")
    actual = {relative: sha256_file(root / relative) for relative in lock.files_sha256}
    mismatches = {
        relative: {"expected": lock.files_sha256[relative], "actual": digest}
        for relative, digest in actual.items()
        if lock.files_sha256[relative] != digest
    }
    if mismatches:
        raise RuntimeError(f"PP-H2 frozen asset drift: {mismatches}")
    return actual


def estimate_cost(manifest: Holdout2Manifest) -> Holdout2CostEstimate:
    usage = HistoricalUsage()
    runs_per_approach = len(manifest.cases) * manifest.repetitions_per_case
    estimated_input = int(
        usage.single_input_tokens_per_case_run * runs_per_approach
        + usage.no_reviewer_input_tokens_per_case_run * runs_per_approach
    )
    estimated_output = int(
        usage.single_output_tokens_per_case_run * runs_per_approach
        + usage.no_reviewer_output_tokens_per_case_run * runs_per_approach
    )
    price = MODEL_PRICES[manifest.model_name]
    cost = (
        Decimal(estimated_input) * price.input_per_million_usd
        + Decimal(estimated_output) * price.output_per_million_usd
    ) / Decimal(1_000_000)
    # H1 empirical cost scaled by 36/8, then rounded upward with roughly 25% headroom.
    single_cap = Decimal("5.10")
    no_reviewer_cap = Decimal("4.60")
    return Holdout2CostEstimate(
        price_snapshot_date="2026-09-15",
        model_name=manifest.model_name,
        input_per_million_usd=str(price.input_per_million_usd),
        output_per_million_usd=str(price.output_per_million_usd),
        estimated_input_tokens=estimated_input,
        estimated_output_tokens=estimated_output,
        empirical_estimated_cost_usd=str(cost.quantize(Decimal("0.000001"))),
        suggested_single_agent_cap_usd=str(single_cap),
        suggested_no_reviewer_cap_usd=str(no_reviewer_cap),
        suggested_total_cap_usd=str(single_cap + no_reviewer_cap),
        estimation_basis=usage.source,
    )


def build_holdout2_plan(
    manifest: Holdout2Manifest,
    *,
    root: Path = Path("."),
) -> Holdout2PlanReport:
    """Validate the task contract and calculate counts, without certifying execution assets."""
    if manifest.model_name != FORMAL_MODEL:
        raise ValueError("PP-H2 model differs from the executable formal client")
    if manifest.reasoning_effort != FORMAL_REASONING_EFFORT:
        raise ValueError("PP-H2 reasoning effort differs from the formal client")
    from app.baseline.prompts import PROMPT_VERSION
    from app.multi_agent.no_reviewer import NO_REVIEWER_PROMPT_VERSION

    if manifest.prompt_versions != {
        "single_agent": PROMPT_VERSION,
        "no_reviewer": NO_REVIEWER_PROMPT_VERSION,
    }:
        raise ValueError("PP-H2 prompt version mismatch")
    if manifest.output_schema_sha256 != diagnosis_schema_sha256():
        raise ValueError("PP-H2 output schema mismatch")
    if manifest.budget.provider_timeout_seconds > manifest.budget.timeout_seconds:
        raise ValueError("provider timeout exceeds workflow deadline")
    if manifest.budget.provider_max_output_tokens > manifest.budget.max_output_tokens:
        raise ValueError("provider output limit exceeds workflow token budget")
    category_counts = Counter(case.primary_category for case in manifest.cases)
    expected = Counter(EXPECTED_CATEGORY_COUNTS)
    if category_counts != expected:
        raise ValueError(f"PP-H2 category distribution drift: {category_counts}")
    leakage = validate_holdout2_leakage(manifest, root=root)
    if not leakage.passed:
        raise ValueError(f"PP-H2 leakage/near-duplicate preflight failed: {leakage}")
    runs_per_approach = len(manifest.cases) * manifest.repetitions_per_case
    base_model_calls = runs_per_approach * 2 + runs_per_approach
    return Holdout2PlanReport(
        suite_id=manifest.suite_id,
        suite_version=manifest.suite_version,
        independent_case_count=len(manifest.cases),
        category_counts={key.value: category_counts[key] for key in Holdout2Category},
        workflow_case_runs=manifest.workflow_case_run_count,
        case_runs_per_approach=runs_per_approach,
        base_model_calls=base_model_calls,
        retry_bounded_model_call_upper=base_model_calls * manifest.budget.retry_max_attempts,
        professional_agent_calls=runs_per_approach * len(SourceType),
        tool_calls=manifest.workflow_case_run_count * len(SourceType),
        runtime_event_counts={
            "behavior_specs": sum(len(case.behavior) for case in manifest.cases),
            "feedback_records": sum(len(case.feedback) for case in manifest.cases),
            "change_records": sum(len(case.changes) for case in manifest.cases),
            "product_events": sum(
                item.observed_denominator
                + item.observed_numerator
                + item.comparison_denominator
                + item.comparison_numerator
                for case in manifest.cases
                for item in case.behavior
            ),
        },
        leakage=leakage,
        cost_estimate=estimate_cost(manifest),
        paid_client_created=False,
    )


def build_holdout2_preflight(
    manifest: Holdout2Manifest,
    *,
    root: Path = Path("."),
    lock_path: Path = Path("evaluation/suites/holdout-v0.2.lock.json"),
) -> Holdout2PreflightReport:
    plan = build_holdout2_plan(manifest, root=root)
    lock = load_holdout2_lock(root / lock_path)
    frozen_hashes = assert_frozen_assets(root, lock)
    return Holdout2PreflightReport(**plan.model_dump(), frozen_asset_hashes=frozen_hashes)


def assert_holdout2_database_ready(settings: Settings, manifest: Holdout2Manifest) -> None:
    investigation_repository = InvestigationRepository(settings)
    golden_repository = GoldenScoringRepository(settings)
    tools = {
        SourceType.behavior: BehaviorTool(BehaviorRepository(settings)),
        SourceType.feedback: FeedbackTool(FeedbackRepository(settings)),
        SourceType.change: ChangeTool(ChangeRepository(settings)),
    }
    failures: list[str] = []
    with runtime_connection(settings) as connection:
        database_name = connection.execute("SELECT current_database()").fetchone()[0]
        if database_name != "productpulse_dev":
            failures.append(f"wrong database: {database_name}")
    for case in manifest.cases:
        try:
            task = investigation_repository.get(case.investigation.investigation_id)
            golden = golden_repository.get_for_investigation(task.investigation_id)
            route = CoordinatorPolicy().route(task)
            if route.sources != list(SourceType):
                failures.append(f"{case.case_id}: route is not all three sources")
            if task.model_dump(mode="json") != case.investigation.model_dump(mode="json"):
                failures.append(f"{case.case_id}: runtime Investigation differs from Manifest")
            if golden.case_version != case.case_version:
                failures.append(f"{case.case_id}: Golden version mismatch")
            if golden.data_snapshot_version != task.data_snapshot_version:
                failures.append(f"{case.case_id}: snapshot mismatch")
            evidence = [
                item
                for source in route.sources
                for item in tools[source].investigate(task.investigation_id)
            ]
            evidence_ids = {item.evidence_id for item in evidence}
            expected_ids = set(case.golden.evidence_role_truth)
            if evidence_ids != expected_ids:
                failures.append(f"{case.case_id}: runtime evidence set mismatch")
            if not set(case.golden.required_evidence_ids).issubset(evidence_ids):
                failures.append(f"{case.case_id}: required evidence missing")
        except Exception as error:
            failures.append(f"{case.case_id}: {type(error).__name__}: {error}")

    with evaluation_connection(settings) as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT case_id, case_version, reasoning_signature "
                "FROM evaluation.holdout2_truth ORDER BY case_id"
            )
            rows = cursor.fetchall()
    truth_rows = {(row["case_id"], row["case_version"]): row["reasoning_signature"] for row in rows}
    for case in manifest.cases:
        if truth_rows.get((case.case_id, case.case_version)) != case.reasoning_signature:
            failures.append(f"{case.case_id}: evaluator truth differs from Manifest")
    if failures:
        raise RuntimeError(
            "PP-H2 database preflight failed before paid Client creation: " + "; ".join(failures)
        )
