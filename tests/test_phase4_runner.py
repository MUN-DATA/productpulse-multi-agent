from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.baseline.budget import RunBudget
from app.baseline.contracts import ModelUsage
from app.baseline.openai_client import StructuredOutputValidationError
from app.multi_agent.phase4_runner import MultiAgentRunner
from app.observability.trace import InMemoryTraceRepository


def report_payload():
    scope = [{"name": "platform", "values": ["android"]}]
    return {
        "investigation_id": "investigation:phase4-test",
        "anomaly_summary": "Synthetic checkout anomaly.",
        "affected_scope": scope,
        "hypotheses": [
            {
                "hypothesis_id": "H1",
                "statement": "A change is supported pending validation.",
                "confidence": "medium",
                "supporting_evidence_ids": ["behavior:1"],
                "contradicting_evidence_ids": [],
                "information_gaps": ["Causality remains unknown."],
            }
        ],
        "known_facts": ["A synthetic metric declined."],
        "unknowns": ["Causality remains unknown."],
        "validation_plan": {
            "recommended_action": "Preview a Mock issue.",
            "target_scope": scope,
            "primary_metrics": ["checkout_conversion"],
            "guardrail_metrics": ["payment_success_rate"],
            "risks": ["Variant imbalance"],
            "stop_conditions": ["Metric declines"],
            "rollback_conditions": ["Guardrail deteriorates"],
        },
        "requires_human_approval": True,
    }


class FakeGraph:
    def __init__(self, *, interrupted: bool) -> None:
        self.interrupted = interrupted

    def invoke(self, input_state, config):
        now = datetime.now(timezone.utc).isoformat()
        report = report_payload()
        state = {
            "routed_sources": ["behavior", "feedback", "change"],
            "evidence": [{"evidence_id": "behavior:1"}],
            "review": {"hypotheses": report["hypotheses"]},
            "report": report,
            "model_usage": {
                "reviewer_round_1": {
                    "input_tokens": 100,
                    "output_tokens": 50,
                    "estimated_cost_usd": "0.002",
                    "attempt_count": 1,
                    "started_at": now,
                    "completed_at": now,
                    "latency_ms": 12,
                }
            },
        }
        if self.interrupted:
            state["__interrupt__"] = [object()]
        return state


class InvalidBillableGraph:
    def invoke(self, input_state, config):
        raise StructuredOutputValidationError(
            "invalid structured output",
            ModelUsage(
                input_tokens=100,
                output_tokens=50,
                estimated_cost_usd=Decimal("0.002"),
            ),
            '{"invalid":true}',
        )


def test_multi_agent_runner_records_model_usage_and_interruption() -> None:
    traces = InMemoryTraceRepository()
    runner = MultiAgentRunner(
        graph=FakeGraph(interrupted=True),
        traces=traces,
        model_name="gpt-test-reviewer",
        prompt_version="multi-agent-reviewer-v0.1",
        budget=RunBudget(
            max_steps=4,
            max_input_tokens=1000,
            max_output_tokens=1000,
        ),
        is_dry_run=True,
    )

    result = runner.run(
        "investigation:phase4-test",
        thread_id="phase4-runner-test",
        run_id="multi-agent:test",
    )

    assert result.status == "interrupted"
    assert result.input_tokens == 100
    assert result.output_tokens == 50
    assert str(result.estimated_cost_usd) == "0.002"
    assert traces.runs[result.run_id]["status"] == "interrupted"
    assert traces.steps[0].step_name == "reviewer_round_1"
    assert traces.steps[0].latency_ms == 12


def test_multi_agent_runner_preserves_billable_usage_when_validation_fails() -> None:
    traces = InMemoryTraceRepository()
    runner = MultiAgentRunner(
        graph=InvalidBillableGraph(),
        traces=traces,
        model_name="gpt-test-reviewer",
        prompt_version="multi-agent-reviewer-v0.2",
        budget=RunBudget(
            max_steps=4,
            max_input_tokens=1000,
            max_output_tokens=1000,
        ),
        is_dry_run=True,
    )

    with pytest.raises(StructuredOutputValidationError):
        runner.run(
            "investigation:phase4-test",
            thread_id="phase4-invalid-output",
            run_id="multi-agent:invalid-output",
        )

    run = traces.runs["multi-agent:invalid-output"]
    assert run["status"] == "failed"
    assert run["input_tokens"] == 100
    assert run["output_tokens"] == 50
    assert run["estimated_cost_usd"] == Decimal("0.002")
