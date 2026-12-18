"""Read-only review hints for known_facts. Never a causal or approval decision."""

from typing import Callable, Literal

from pydantic import Field

from app.models.diagnosis import DiagnosisReport, StrictModel
from app.models.evidence import EvidenceEnvelope


class FactCitation(StrictModel):
    fact_index: int = Field(ge=0)
    evidence_id: str = Field(min_length=1)


class ReviewHint(StrictModel):
    fact_index: int
    evidence_id: str
    source_record_ids: list[str]
    statement: str
    evidence_excerpt: str
    model_suggestion: Literal["supported", "refuted", "insufficient"] | None = None
    status: Literal["review_required", "unavailable"]
    reason: str
    # Even unanimous supported suggestions cannot bypass review.
    authoritative: Literal[False] = False


class StatementReview(StrictModel):
    investigation_id: str
    hints: list[ReviewHint]
    model_calls: int
    changes_diagnosis: Literal[False] = False
    changes_approval: Literal[False] = False


def review_known_facts(
    report: DiagnosisReport,
    evidence: list[EvidenceEnvelope],
    citations: list[FactCitation],
    classify: Callable[[str, EvidenceEnvelope], str],
    max_calls: int = 8,
) -> StatementReview:
    """Caller supplies explicit citations; no automatic extraction from hypotheses.

    A classifier must enforce its own hard execution timeout. This synchronous helper
    bounds calls, performs no retries, and never turns a prediction into a factual verdict.
    Evidence must come from the investigation's repository/tool scope, not an LLM.
    """
    if type(max_calls) is not int or not 0 <= max_calls <= 8:
        raise ValueError("max_calls must be an integer between zero and eight")
    by_id = {e.evidence_id: e for e in evidence}
    if len(by_id) != len(evidence):
        raise ValueError("duplicate evidence IDs")
    pairs = [(c.fact_index, c.evidence_id) for c in citations]
    if len(set(pairs)) != len(pairs):
        raise ValueError("duplicate fact citation")
    # Validate every reference before any model call.
    for citation in citations:
        if citation.fact_index >= len(report.known_facts):
            raise ValueError("only existing known_facts can be reviewed")
        if citation.evidence_id not in by_id:
            raise ValueError("unknown evidence reference")
    hints, calls = [], 0
    for citation in citations:
        item = by_id[citation.evidence_id]
        statement = report.known_facts[citation.fact_index]
        suggestion = None
        reason = "call_budget_exhausted"
        if calls < max_calls:
            calls += 1
            try:
                suggestion = classify(statement, item.model_copy(deep=True))
                if suggestion not in ("supported", "refuted", "insufficient"):
                    suggestion, reason = None, "invalid_model_output"
                else:
                    reason = "model_suggestion_requires_source_review"
            except TimeoutError:
                reason = "classifier_timeout"
            except Exception:
                # Do not disclose client exception text, credentials or stack traces.
                reason = "classifier_failure"
        hints.append(
            ReviewHint(
                fact_index=citation.fact_index,
                evidence_id=item.evidence_id,
                source_record_ids=list(item.source_record_ids),
                statement=statement,
                evidence_excerpt=item.summary,
                model_suggestion=suggestion,
                status="review_required" if suggestion is not None else "unavailable",
                reason=reason,
            )
        )
    return StatementReview(investigation_id=report.investigation_id, hints=hints, model_calls=calls)
