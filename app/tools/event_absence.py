"""Optional database-backed absence review; never asserts ingestion completeness."""

from app.analytics.structured_review import (
    AbsenceClaim,
    LedgerFact,
    StructuredDecision,
    review_absence,
)
from app.models.diagnosis import StrictModel
from app.models.evidence import EvidenceEnvelope
from app.repositories.event_absence import EventAbsenceRepository, EventCountReceipt


class EventAbsenceReview(StrictModel):
    receipt: EventCountReceipt
    evidence: EvidenceEnvelope
    decision: StructuredDecision


class EventAbsenceTool:
    def __init__(self, repository: EventAbsenceRepository):
        self.repository = repository

    def review(self, investigation_id: str, claim: AbsenceClaim) -> EventAbsenceReview:
        receipt = self.repository.count(investigation_id, claim)
        if (
            receipt.investigation_id != investigation_id
            or receipt.investigation_id != claim.subject
            or receipt.scope != claim.scope
            or receipt.event != claim.event
            or receipt.start != claim.start
            or receipt.end != claim.end
        ):
            raise ValueError("repository receipt does not match requested claim")
        if (receipt.count > 0) != (receipt.witness_event_id is not None):
            raise ValueError("count/witness mismatch")
        record_ids = [receipt.query_id]
        if receipt.witness_event_id:
            record_ids.append(receipt.witness_event_id)
        evidence = EvidenceEnvelope(
            evidence_id=receipt.query_id,
            source_type="behavior",
            source_record_ids=record_ids,
            observed_start=receipt.start,
            observed_end=receipt.end,
            collected_at=receipt.queried_at,
            scope=receipt.scope,
            summary=f"Observed {receipt.count} stored {receipt.event} events.",
            evidence_kind="aggregate",
            provenance={
                "tool": "event_absence_tool",
                "attestation_scope": "stored_database_records_only",
                "external_source_authenticated": None,
                "source_authoritative": None,
                "investigation_id": investigation_id,
                "data_snapshot_version": receipt.snapshot,
                "window_semantics": "[start,end)",
                "query_receipt_id": receipt.query_id,
                "witness_event_id": receipt.witness_event_id,
            },
            limitations=[
                "Stored events only; ingestion completeness and finality are unknown.",
                "Query receipt is a query reference, not an observed event.",
                "collected_at records query time, not original event ingestion time.",
            ],
        )
        fact = LedgerFact(
            evidence_id=evidence.evidence_id,
            record_ids=record_ids,
            subject=claim.subject,
            event=claim.event,
            count=receipt.count,
            # Attests this SQL count only, never the external producer identity.
            authenticated=True,
            # No watermark/completeness registry exists in the current runtime schema.
            exhaustive=None,
            finalized=None,
        )
        return EventAbsenceReview(
            receipt=receipt, evidence=evidence, decision=review_absence(claim, [fact], [evidence])
        )
