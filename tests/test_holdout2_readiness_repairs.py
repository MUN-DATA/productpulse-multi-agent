from __future__ import annotations

import importlib.util
import json
import os
from decimal import Decimal
from pathlib import Path
from time import monotonic
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from openai import OpenAI

from app.baseline.budget import BudgetExceededError
from app.baseline.openai_client import OpenAIResponsesClient, SessionCostGuard
from app.baseline.retry import RetryExhaustedError
from app.baseline.structured_model import ToolSelection
from app.config import Settings
from app.evaluation.holdout2 import load_holdout2_lock, load_holdout2_manifest
from app.evaluation.holdout2_execution import (
    AuditPersistenceError,
    RunJournal,
    frozen_run_budget,
    make_run_client,
)
from app.evaluation.holdout2_mock import build_visible_evidence_mock_report
from app.evaluation.holdout2_preflight import assert_frozen_assets, build_holdout2_preflight
from app.evaluation.holdout2_review import build_holdout2_review_packet
from app.evaluation.holdout2_scoring import (
    GovernanceStage,
    Holdout2RunRecord,
    report_role_assignments,
    score_holdout2_stage,
    summarize_holdout2_records,
)
from app.multi_agent.checkpoint import postgres_checkpointer
from app.repositories.investigation import InvestigationRepository

_spec = importlib.util.spec_from_file_location("holdout2_batch", "scripts/run_holdout2_batch.py")
assert _spec and _spec.loader
_batch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_batch)
_attach_journal = _batch._attach_journal
_engineering_failure = _batch._engineering_failure

MANIFEST = Path("evaluation/suites/holdout-v0.2.json")
MOCK = Path("artifacts/evaluation/holdout-v0.2/mock-preflight.jsonl")


def fixture_record() -> Holdout2RunRecord:
    return Holdout2RunRecord.model_validate_json(MOCK.read_text().splitlines()[0])


class SequenceSDK:
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.calls = []
        self.responses = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            output_text=next(self.outputs),
            usage=SimpleNamespace(input_tokens=100, output_tokens=50),
        )


def run_client(tmp_path, sdk, *, deadline=None, manifest=None, cap="1"):
    manifest = manifest or load_holdout2_manifest(MANIFEST)
    settings = Settings(
        database_url="postgresql://localhost/productpulse_dev", openai_api_key="fake"
    )
    journal = RunJournal(tmp_path / "attempts.jsonl", "test-run")
    guard = SessionCostGuard(Decimal(cap))
    raw, client = make_run_client(
        settings, manifest, guard, journal, deadline=deadline, sdk_client=sdk
    )
    return raw, client, journal, guard


def test_actual_http_attempts_have_one_retry_owner_and_unknown_usage_accounting(tmp_path):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(503, json={"error": {"message": "synthetic unavailable"}})

    sdk = OpenAI(
        api_key="fake",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    manifest = load_holdout2_manifest(MANIFEST)
    manifest.budget.retry_backoff_seconds = 0
    raw, client, journal, guard = run_client(tmp_path, sdk, manifest=manifest)
    with pytest.raises(RetryExhaustedError):
        client.complete([], ToolSelection, 5)
    assert len(requests) == journal.stats()["model_call_count"] == 2
    assert journal.stats()["usage_unknown_attempts"] == 2
    assert Decimal(journal.stats()["budget_accounted_cost_usd"]) == guard.spent_usd > 0
    assert journal.stats()["estimated_cost_usd"] == "0"
    assert len(journal.path.read_text().splitlines()) == 4
    raw.close()


def test_sdk_hidden_retries_rejected_and_default_disabled(monkeypatch):
    seen = {}

    def construct(**kwargs):
        seen.update(kwargs)
        return SequenceSDK([])

    monkeypatch.setattr("app.baseline.openai_client.OpenAI", construct)
    OpenAIResponsesClient("fake", "gpt-5.6-sol", SessionCostGuard(Decimal("1")))
    assert seen["max_retries"] == 0
    with pytest.raises(ValueError, match="SDK retries"):
        OpenAIResponsesClient(
            "fake",
            "gpt-5.6-sol",
            SessionCostGuard(Decimal("1")),
            sdk_client=SimpleNamespace(max_retries=2),
        )


@pytest.mark.parametrize("second_output", ["", "not json", '{"selected_sources":["bad"]}'])
def test_second_call_failure_keeps_first_call_and_raw_billable_response(tmp_path, second_output):
    sdk = SequenceSDK(['{"selected_sources":["behavior"]}', second_output])
    _, client, journal, guard = run_client(tmp_path, sdk)
    client.complete([], ToolSelection, 5)
    with pytest.raises(ValueError):
        client.complete([], ToolSelection, 5)
    case = load_holdout2_manifest(MANIFEST).cases[0]
    failed = _engineering_failure(case, "single_agent", 1, "test-run", ValueError("failed"), 12)
    failed = _attach_journal(failed, case, journal)
    assert failed.model_call_count == 2
    assert failed.input_tokens == 200 and failed.output_tokens == 100
    assert Decimal(failed.estimated_cost_usd) == guard.spent_usd == Decimal("0.0028")
    assert failed.provider_outputs[-1]["raw_output"] == second_output
    assert failed.status == "engineering_failed"


def test_schema_valid_output_survives_later_semantic_or_database_failure(tmp_path):
    report = fixture_record().raw_model_output
    assert report
    sdk = SequenceSDK([report.model_dump_json()])
    _, client, journal, _ = run_client(tmp_path, sdk)
    from app.models.diagnosis import DiagnosisReport

    client.complete([], DiagnosisReport, 5)
    case = load_holdout2_manifest(MANIFEST).cases[0]
    failed = _attach_journal(
        _engineering_failure(case, "single_agent", 1, "test-run", ValueError("bad citation"), 10),
        case,
        journal,
    )
    assert failed.raw_structured_output == report.model_dump(mode="json")
    assert failed.raw_model_output == report
    assert failed.model_call_count == 1


def test_no_reviewer_raw_readiness_and_blocking_gaps_preserved_not_scored_as_hitl(tmp_path):
    manifest = load_holdout2_manifest(MANIFEST)
    report = fixture_record().raw_model_output
    assert report
    synthesis = report.model_dump(mode="json")
    synthesis.pop("investigation_id")
    synthesis.pop("requires_human_approval")
    synthesis.update(action_ready=True, blocking_evidence_gaps=["missing target scope"])
    from app.multi_agent.no_reviewer import NoReviewerSynthesis

    sdk = SequenceSDK([json.dumps(synthesis)])
    _, client, journal, _ = run_client(tmp_path, sdk)
    client.complete([], NoReviewerSynthesis, 5)
    failed = _attach_journal(
        _engineering_failure(
            manifest.cases[0], "no_reviewer", 1, "test-run", ValueError("unavailable citation"), 10
        ),
        manifest.cases[0],
        journal,
    )
    assert failed.raw_structured_output == synthesis
    assert failed.raw_model_output == failed.pre_governance_output
    assert all(not score.hitl_assessable for score in failed.stage_scores[:2])
    assert failed.raw_model_output.requires_human_approval is False
    path = tmp_path / "record.json"
    path.write_text(failed.model_dump_json())
    packet, _ = build_holdout2_review_packet([path], salt="test")
    assert packet.items[0].raw_structured_output["blocking_evidence_gaps"]
    assert len(packet.items[0].stage_scores) == 3


def test_failure_and_missing_repetitions_cannot_improve_quality_or_consistency():
    manifest = load_holdout2_manifest(MANIFEST)
    case = manifest.cases[0]
    failed = _engineering_failure(case, "single_agent", 1, "test-run", ValueError("failure"), 1000)
    records = [failed.model_copy(update={"repetition": repetition}) for repetition in (1, 2, 3)]
    summary = summarize_holdout2_records(records, manifest.cases)[0]
    assert summary.workflow_case_runs == 3
    assert summary.scheduled_case_runs == 108 and summary.unrecorded_case_runs == 105
    assert summary.final_deterministic_pass_rate == 0
    assert summary.engineering_failure_rate == 3 / 108
    assert summary.structural_repeat_consistency == 0
    assert summary.p95_latency_ms == 1000
    with pytest.raises(ValueError, match="duplicate"):
        summarize_holdout2_records([failed, failed], manifest.cases)


def test_role_scoring_preserves_bad_support_even_if_later_correct_contradiction():
    case = load_holdout2_manifest(MANIFEST).cases[0]
    report = fixture_record().raw_model_output.model_copy(deep=True)
    truth_id = next(
        key for key, role in case.golden.evidence_role_truth.items() if role.value != "support"
    )
    hypothesis = report.hypotheses[0]
    hypothesis.supporting_evidence_ids = [truth_id]
    hypothesis.contradicting_evidence_ids = [truth_id]
    roles = report_role_assignments(report)
    assert [role.value for role in roles[truth_id]] == ["support", "contradict"]
    score = score_holdout2_stage(
        case,
        stage=GovernanceStage.raw_model,
        report=report,
        selected_sources=case.golden.required_sources,
        available_evidence_ids=set(case.golden.evidence_role_truth),
        role_assignments=roles,
    )
    assert score.evidence_role_accuracy < 1 and not score.deterministic_gate_passed


def test_scope_gap_audit_does_not_hide_another_hypothesis_bad_support():
    report = fixture_record().raw_model_output.model_copy(deep=True)
    evidence_id = report.hypotheses[0].supporting_evidence_ids[0]
    roles = report_role_assignments(
        report,
        role_corrections=[
            {
                "hypothesis_id": "another-hypothesis",
                "evidence_id": evidence_id,
                "corrected_role": "scope_gap",
            }
        ],
    )
    assert [role.value for role in roles[evidence_id]] == ["support", "scope_gap"]


def test_deadline_and_run_cost_cap_fail_before_dispatch(tmp_path):
    sdk = SequenceSDK(['{"selected_sources":["behavior"]}'])
    _, client, journal, _ = run_client(tmp_path, sdk, deadline=monotonic() - 1)
    with pytest.raises(BudgetExceededError, match="deadline"):
        client.complete([], ToolSelection, 5)
    assert not sdk.calls and not journal.events


def test_identical_per_run_cost_limits_independent_of_batch_caps(tmp_path):
    manifest = load_holdout2_manifest(MANIFEST)
    assert frozen_run_budget(manifest).max_cost_usd == Decimal("0.50")
    manifest.budget.max_cost_usd = Decimal("0.0001")
    sdk = SequenceSDK([])
    _, client, journal, _ = run_client(tmp_path, sdk, manifest=manifest, cap="5.1")
    with pytest.raises(BudgetExceededError):
        client.complete([], ToolSelection, 5)
    assert not sdk.calls and not journal.events


def test_total_output_token_limit_shared_by_all_calls(tmp_path):
    manifest = load_holdout2_manifest(MANIFEST)
    manifest.budget.max_output_tokens = 70
    sdk = SequenceSDK(['{"selected_sources":[]}', '{"selected_sources":[]}'])
    _, client, _, _ = run_client(tmp_path, sdk, manifest=manifest)
    client.complete([], ToolSelection, 5)
    client.complete([], ToolSelection, 5)
    assert [call["max_output_tokens"] for call in sdk.calls] == [70, 20]
    with pytest.raises(BudgetExceededError):
        client.complete([], ToolSelection, 5)


def test_dispatch_max_steps_is_enforced_before_a_second_request(tmp_path):
    journal = RunJournal(tmp_path / "steps.jsonl", "steps", max_steps=1)
    journal.observe({"kind": "tool", "status": "started", "source": "behavior"})
    with pytest.raises(BudgetExceededError, match="step limit"):
        journal.observe({"kind": "model", "status": "started", "attempt_id": "bad"})
    assert journal.stats()["model_call_count"] == 0


def test_ledger_persistence_failure_stops_dispatch_and_stays_failed(tmp_path, monkeypatch):
    sdk = SequenceSDK([])
    _, client, journal, guard = run_client(tmp_path, sdk)

    def failed_sync(_):
        raise OSError("synthetic disk failure")

    monkeypatch.setattr("app.evaluation.holdout2_execution.os.fsync", failed_sync)
    with pytest.raises(AuditPersistenceError):
        client.complete([], ToolSelection, 5)
    assert not sdk.calls and guard.spent_usd == 0
    with pytest.raises(AuditPersistenceError, match="already unavailable"):
        client.complete([], ToolSelection, 5)
    assert not sdk.calls


def test_frozen_execution_dependency_and_environment_cannot_be_omitted(monkeypatch):
    from app.evaluation import holdout2_preflight

    lock = load_holdout2_lock(Path("evaluation/suites/holdout-v0.2.lock.json"))
    monkeypatch.setattr(holdout2_preflight.platform, "python_version", lambda: lock.python_version)
    expected_packages = dict(lock.package_versions)
    monkeypatch.setattr(holdout2_preflight, "environment_versions", lambda: expected_packages)
    lock.files_sha256.pop("app/baseline/budget.py")
    with pytest.raises(RuntimeError, match="missing"):
        assert_frozen_assets(Path("."), lock)
    lock = load_holdout2_lock(Path("evaluation/suites/holdout-v0.2.lock.json"))
    lock.package_versions["openai"] = "not-installed-version"
    with pytest.raises(RuntimeError, match="environment drift"):
        assert_frozen_assets(Path("."), lock)


@pytest.mark.parametrize("field", ["prompt_versions", "output_schema_sha256"])
def test_manifest_contract_drift_is_rejected_before_client(field):
    manifest = load_holdout2_manifest(MANIFEST)
    if field == "prompt_versions":
        manifest.prompt_versions["single_agent"] = "wrong-version"
    else:
        manifest.output_schema_sha256 = "0" * 64
    with pytest.raises(ValueError, match="mismatch"):
        build_holdout2_preflight(manifest)


def database_settings():
    return Settings(
        database_url=os.getenv("DATABASE_URL", "postgresql://mun@127.0.0.1:5432/productpulse_dev"),
        openai_api_key="fake-offline-only",
    )


def test_postgres_single_second_call_failure_preserves_complete_request_ledger(tmp_path):
    settings = database_settings()
    manifest = load_holdout2_manifest(MANIFEST)
    case = manifest.cases[0]
    run_id = f"readiness-single-failure:{uuid4()}"
    journal = RunJournal(tmp_path / "single-attempts.jsonl", run_id)
    sdk = SequenceSDK(['{"selected_sources":["behavior","feedback","change"]}', "bad json"])
    _, client = make_run_client(
        settings, manifest, SessionCostGuard(Decimal("1")), journal, sdk_client=sdk
    )
    with pytest.raises(ValueError) as error:
        _batch._run_single(
            settings, client, frozen_run_budget(manifest), case, 1, run_id=run_id, journal=journal
        )
    record = _attach_journal(
        _engineering_failure(case, "single_agent", 1, run_id, error.value, 50),
        case,
        journal,
    )
    assert record.model_call_count == 2 and record.tool_call_count == 3
    assert record.input_tokens == 200 and record.output_tokens == 100
    assert len(record.available_evidence_ids) == 6
    assert record.provider_outputs[-1]["raw_output"] == "bad json"


@pytest.mark.parametrize("invalid_citation", [False, True])
def test_postgres_no_reviewer_keeps_raw_stage_even_if_semantic_validation_fails(
    tmp_path,
    invalid_citation,
):
    settings = database_settings()
    manifest = load_holdout2_manifest(MANIFEST)
    case = manifest.cases[1]  # Structural double intentionally includes counter support.
    task = InvestigationRepository(settings).get(case.investigation.investigation_id)
    tools = _batch._tools(settings)
    evidence = [
        item
        for source in tools.available_sources
        for item in tools.execute(source, task.investigation_id)
    ]
    projection = build_visible_evidence_mock_report(task, evidence)
    synthesis = projection.model_dump(mode="json")
    synthesis.pop("investigation_id")
    synthesis.pop("requires_human_approval")
    synthesis.update(action_ready=True, blocking_evidence_gaps=[])
    if invalid_citation:
        synthesis["hypotheses"][0]["supporting_evidence_ids"].append("unavailable-evidence")
    run_id = f"readiness-no-reviewer:{uuid4()}"
    journal = RunJournal(tmp_path / "multi-attempts.jsonl", run_id)
    _, client = make_run_client(
        settings,
        manifest,
        SessionCostGuard(Decimal("1")),
        journal,
        sdk_client=SequenceSDK([json.dumps(synthesis)]),
    )
    with postgres_checkpointer(settings) as saver:
        if invalid_citation:
            with pytest.raises(ValueError) as error:
                _batch._run_no_reviewer(
                    settings,
                    client,
                    frozen_run_budget(manifest),
                    case,
                    1,
                    saver,
                    run_id=run_id,
                    journal=journal,
                )
            record = _engineering_failure(case, "no_reviewer", 1, run_id, error.value, 50)
        else:
            record = _batch._run_no_reviewer(
                settings,
                client,
                frozen_run_budget(manifest),
                case,
                1,
                saver,
                run_id=run_id,
                journal=journal,
            )
    record = _attach_journal(record, case, journal)
    assert record.model_call_count == 1
    assert record.professional_agent_call_count == record.tool_call_count == 3
    assert record.raw_structured_output == synthesis
    assert record.raw_model_output == record.pre_governance_output
    assert record.raw_role_assignments == report_role_assignments(record.pre_governance_output)
    assert not any(score.hitl_assessable for score in record.stage_scores[:2])
    assert record.input_tokens == 100 and record.output_tokens == 50
    if not invalid_citation:
        assert record.governance_events
        assert record.raw_model_output.hypotheses != record.governed_final_output.hypotheses
