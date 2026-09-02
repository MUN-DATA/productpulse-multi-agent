from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.baseline.contracts import ModelCallResult, ModelUsage
from app.evaluation.direct_llm import (
    DirectLLMSanityModel,
    DirectLLMSynthesis,
    build_direct_llm_messages,
    public_task_payload,
)
from app.models.diagnosis import (
    ConfidenceLevel,
    RootCauseHypothesis,
    ScopeDimension,
    ValidationPlan,
)
from app.models.investigation import InvestigationTask, RequestedAction

UTC = timezone.utc


def make_task() -> InvestigationTask:
    return InvestigationTask(
        investigation_id="investigation:direct-test",
        query="A public checkout metric declined after release.",
        metric_key="checkout_conversion",
        observation_start=datetime(2026, 8, 2, tzinfo=UTC),
        observation_end=datetime(2026, 8, 3, tzinfo=UTC),
        comparison_start=datetime(2026, 7, 30, tzinfo=UTC),
        comparison_end=datetime(2026, 8, 1, tzinfo=UTC),
        requested_scope={"platforms": ["android"]},
        release_hint="v1",
        requested_action=RequestedAction.draft_issue,
        data_snapshot_version="secret-snapshot-v1",
    )


def make_synthesis(*, citation: str | None = None) -> DirectLLMSynthesis:
    scope = [ScopeDimension(name="platform", values=["android"])]
    return DirectLLMSynthesis(
        anomaly_summary="A public metric reportedly declined.",
        affected_scope=scope,
        hypotheses=[
            RootCauseHypothesis(
                hypothesis_id="H1",
                statement="A release regression is one unverified possibility.",
                confidence=ConfidenceLevel.low,
                supporting_evidence_ids=[citation] if citation else [],
                contradicting_evidence_ids=[],
                information_gaps=["No internal evidence is available."],
            )
        ],
        known_facts=["The user reported a metric decline."],
        unknowns=["All internal evidence is unavailable."],
        validation_plan=ValidationPlan(
            recommended_action="Collect internal evidence before acting.",
            target_scope=scope,
            primary_metrics=["checkout_conversion"],
            guardrail_metrics=["payment_success_rate"],
            risks=["Acting on an unsupported guess"],
            stop_conditions=["Evidence contradicts the hypothesis"],
            rollback_conditions=[],
        ),
    )


class FakeStructuredClient:
    model_name = "gpt-test-sol"

    def __init__(self, synthesis: DirectLLMSynthesis) -> None:
        self.synthesis = synthesis

    def complete(self, messages, response_model, timeout_seconds):
        return ModelCallResult(self.synthesis, ModelUsage(), attempt_count=1)


def test_direct_llm_public_payload_excludes_snapshot_and_evidence() -> None:
    task = make_task()
    payload = public_task_payload(task)
    messages = build_direct_llm_messages(task)

    assert "data_snapshot_version" not in payload
    assert "secret-snapshot-v1" not in messages[1].content
    assert "evidence" not in payload
    assert set(DirectLLMSynthesis.model_json_schema()["required"]) == set(
        DirectLLMSynthesis.model_json_schema()["properties"]
    )


def test_direct_llm_returns_same_public_schema_without_hitl() -> None:
    result = DirectLLMSanityModel(FakeStructuredClient(make_synthesis())).diagnose(
        make_task()
    )

    assert result.value.investigation_id == "investigation:direct-test"
    assert result.value.requires_human_approval is False
    assert result.value.hypotheses[0].supporting_evidence_ids == []


def test_direct_llm_rejects_invented_evidence_id() -> None:
    model = DirectLLMSanityModel(
        FakeStructuredClient(make_synthesis(citation="behavior:invented"))
    )
    with pytest.raises(ValueError, match="must not invent"):
        model.diagnose(make_task())
