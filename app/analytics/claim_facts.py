"""Optional deterministic fact calculations; never produces evidence-role or approval labels."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.analytics.metrics import compare_rates
from app.models.evidence import EvidenceEnvelope


@dataclass(frozen=True)
class ComputedFact:
    evidence_id: str
    source_record_ids: tuple[str, ...]
    operation: str
    value: str


def rate_fact(evidence: EvidenceEnvelope, numerator: int, denominator: int) -> ComputedFact:
    if type(numerator) is not int or type(denominator) is not int:
        raise ValueError("counts must be integers")
    rate = compare_rates(numerator, denominator, numerator, denominator).observed
    return ComputedFact(
        evidence.evidence_id,
        tuple(evidence.source_record_ids),
        "rate_percent",
        str(rate * Decimal(100)),
    )


def order_fact(
    evidence: EvidenceEnvelope, first: datetime, second: datetime, synchronized: bool
) -> ComputedFact:
    if type(synchronized) is not bool:
        raise ValueError("clock synchronization must be boolean")
    if first.utcoffset() is None or second.utcoffset() is None:
        raise ValueError("timezone-aware event times required")
    value = "unknown"
    if synchronized:
        value = "before" if first < second else "after" if first > second else "simultaneous"
    return ComputedFact(
        evidence.evidence_id, tuple(evidence.source_record_ids), "event_order", value
    )


def absence_fact(
    evidence: EvidenceEnvelope,
    observed_events: int,
    query_time: datetime,
    maximum_delay_seconds: int,
    exhaustive: bool,
) -> ComputedFact:
    if (
        type(observed_events) is not int
        or observed_events < 0
        or type(maximum_delay_seconds) is not int
        or maximum_delay_seconds < 0
        or type(exhaustive) is not bool
    ):
        raise ValueError("invalid collection metadata")
    if query_time.utcoffset() is None or evidence.observed_end.utcoffset() is None:
        raise ValueError("timezone-aware times required")
    elapsed = (query_time - evidence.observed_end).total_seconds()
    value = (
        "events_present"
        if observed_events
        else (
            "no_events_in_finalized_window"
            if exhaustive and elapsed >= maximum_delay_seconds
            else "collection_not_finalized"
        )
    )
    return ComputedFact(
        evidence.evidence_id, tuple(evidence.source_record_ids), "collection_status", value
    )


def semantic_payload(evidence: EvidenceEnvelope) -> dict:
    """Expose existing source evidence without role hints, limitations, or evaluator fields.

    This is an explicit optional adapter, not a change to the default tool path.
    Structured values for calculations must come from trusted tool outputs, not LLM extraction.
    """
    if evidence.observed_end < evidence.observed_start:
        raise ValueError("inverted observation window")
    return {
        "evidence_id": evidence.evidence_id,
        "source_record_ids": list(evidence.source_record_ids),
        "text": evidence.summary,
        "scope": evidence.scope,
        "window": {
            "start": evidence.observed_start.isoformat(),
            "end": evidence.observed_end.isoformat(),
        },
    }
