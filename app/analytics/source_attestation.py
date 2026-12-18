"""Receipt preflight only: self-declared receipts never establish source trust."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from app.models.diagnosis import StrictModel

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class SourceBinding(StrictModel):
    source_id: Identifier
    record_id: Identifier
    snapshot: Identifier
    payload_sha256: Digest


class AuthorityScope(StrictModel):
    policy_ref: Identifier
    subject: Identifier
    predicate: Identifier
    scope: dict[Identifier, Identifier] = Field(min_length=1)


class SourceReceipt(StrictModel):
    schema_version: Literal["source-receipt-v0.1"] = "source-receipt-v0.1"
    receipt_id: Identifier
    binding: SourceBinding
    verifier_id: Identifier
    method: Literal["signature", "authenticated_connector", "manual_review"]
    proof_ref: Identifier
    reported_outcome: Literal["verified", "rejected", "unknown"]
    checked_at: datetime
    valid_until: datetime
    authority: AuthorityScope | None = None

    @model_validator(mode="after")
    def validate_times(self):
        if (
            self.checked_at.utcoffset() is None
            or self.valid_until.utcoffset() is None
            or self.checked_at >= self.valid_until
        ):
            raise ValueError("nonempty timezone-aware validity interval required")
        return self


class ReceiptPreflight(StrictModel):
    receipt_id: str | None
    authenticated: None = None
    authoritative: None = None
    eligible_for_verification: bool
    reasons: list[str]
    changes_approval: Literal[False] = False


def preflight_receipt(
    receipt: SourceReceipt | None,
    expected: SourceBinding,
    *,
    now: datetime,
    requested_authority: AuthorityScope | None = None,
) -> ReceiptPreflight:
    """Check binding/freshness; does NOT verify identity, proof or revocation.

    expected must come from a controlled repository, never from the receipt itself.
    No proof URI is dereferenced and no declared outcome becomes a trusted flag.
    """
    if now.utcoffset() is None:
        raise ValueError("timezone-aware check time required")
    if receipt is None:
        return ReceiptPreflight(
            receipt_id=None, eligible_for_verification=False, reasons=["missing_receipt"]
        )
    reasons = []
    if receipt.binding != expected:
        reasons.append("record_binding_mismatch")
    if not receipt.checked_at <= now < receipt.valid_until:
        reasons.append("outside_validity_interval")
    if receipt.reported_outcome != "verified":
        reasons.append("receipt_does_not_report_verification")
    if requested_authority is not None and receipt.authority != requested_authority:
        reasons.append("authority_scope_mismatch")
    eligible = not reasons
    # Even a valid-looking receipt still needs an independently trusted verifier.
    reasons.append("trusted_verifier_and_revocation_check_unavailable")
    return ReceiptPreflight(
        receipt_id=receipt.receipt_id, eligible_for_verification=eligible, reasons=reasons
    )
