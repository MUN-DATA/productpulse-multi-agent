from datetime import datetime, timezone

import pytest

from app.analytics.statement_review import FactCitation, review_known_facts
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import EvidenceEnvelope


def inputs():
    report = DiagnosisReport.model_validate(
        {
            "investigation_id": "synthetic-shadow",
            "anomaly_summary": "Needs review",
            "affected_scope": [],
            "known_facts": ["The change was committed."],
            "unknowns": [],
            "hypotheses": [
                {
                    "hypothesis_id": "h1",
                    "statement": "The change caused the anomaly.",
                    "confidence": "low",
                    "supporting_evidence_ids": [],
                    "contradicting_evidence_ids": [],
                    "information_gaps": [],
                }
            ],
            "validation_plan": {
                "recommended_action": "diagnose_only",
                "target_scope": [],
                "primary_metrics": [],
                "guardrail_metrics": [],
                "risks": [],
                "stop_conditions": [],
                "rollback_conditions": [],
            },
            "requires_human_approval": False,
        }
    )
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    evidence = EvidenceEnvelope(
        evidence_id="e1",
        source_type="change",
        source_record_ids=["raw1"],
        observed_start=now,
        observed_end=now,
        collected_at=now,
        scope={"platform": "web"},
        summary="Dry run, no database transaction committed.",
        evidence_kind="change_record",
        provenance={},
        limitations=[],
    )
    return report, evidence, [FactCitation(fact_index=0, evidence_id="e1")]


@pytest.mark.parametrize("suggestion", ["supported", "refuted", "insufficient"])
def test_even_wrong_supported_is_only_review_hint(suggestion):
    report, evidence, citations = inputs()
    before = report.model_dump_json()
    out = review_known_facts(report, [evidence], citations, lambda *_: suggestion)
    assert out.hints[0].status == "review_required"
    assert out.hints[0].authoritative is False
    assert out.hints[0].evidence_excerpt == evidence.summary
    assert out.hints[0].source_record_ids == ["raw1"]
    assert not out.changes_approval and not out.changes_diagnosis
    assert report.model_dump_json() == before


def test_all_references_checked_before_call():
    report, evidence, citations = inputs()
    calls = []
    citations.append(FactCitation(fact_index=1, evidence_id="e1"))
    with pytest.raises(ValueError, match="known_facts"):
        review_known_facts(report, [evidence], citations, lambda *_: calls.append(1))
    assert not calls


@pytest.mark.parametrize(
    "kind,reason",
    [
        ("bad", "invalid_model_output"),
        ("timeout", "classifier_timeout"),
        ("failure", "classifier_failure"),
    ],
)
def test_failure_never_retries_or_changes_report(kind, reason):
    report, evidence, citations = inputs()
    calls = []

    def classifier(*_):
        calls.append(1)
        if kind == "timeout":
            raise TimeoutError("secret")
        if kind == "failure":
            raise RuntimeError("secret")
        return "wrong label"

    out = review_known_facts(report, [evidence], citations, classifier)
    assert calls == [1]
    assert out.hints[0].reason == reason
    assert out.hints[0].status == "unavailable"
    assert "secret" not in out.model_dump_json()


def test_zero_budget_prevents_execution():
    report, evidence, citations = inputs()
    out = review_known_facts(report, [evidence], citations, lambda *_: pytest.fail(), max_calls=0)
    assert out.model_calls == 0
    assert out.hints[0].reason == "call_budget_exhausted"


def test_model_payload_excludes_role_hints_and_requires_explicit_scope():
    from experiments.evidence_relation_classifier.statement_shadow import model_row
    from experiments.evidence_relation_classifier.v3_semantic import messages

    _, evidence, _ = inputs()
    with pytest.raises(ValueError, match="scope"):
        model_row("A fact", evidence)
    evidence.scope = {"platform": "web", "region": "synthetic", "cohort": "target"}
    evidence.limitations = ["golden-secret"]
    evidence.provenance = {"label": "golden-secret"}
    text = str(messages(model_row("A fact", evidence)))
    assert "golden-secret" not in text and "change_record" not in text


def test_process_timeout_is_recorded_and_not_retried(tmp_path, monkeypatch):
    import json
    import subprocess

    from experiments.evidence_relation_classifier import statement_shadow as shadow

    report, evidence, citations = inputs()
    source = tmp_path / "input.json"
    source.write_text(
        json.dumps(
            {
                "report": report.model_dump(mode="json"),
                "evidence": [evidence.model_dump(mode="json")],
                "citations": [c.model_dump() for c in citations],
            }
        )
    )
    calls = []

    def timeout(command, **kwargs):
        calls.append(kwargs["timeout"])
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(shadow.subprocess, "run", timeout)
    output = tmp_path / "result.jsonl"
    with pytest.raises(subprocess.TimeoutExpired):
        shadow.run(source, output)
    assert calls == [180]
    assert json.loads(output.read_text().splitlines()[-1])["status"] == "failed"
