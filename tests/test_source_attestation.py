from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.analytics.source_attestation import (
    AuthorityScope,
    SourceBinding,
    SourceReceipt,
    preflight_receipt,
)


def fixture():
    now = datetime(2026, 11, 24, tzinfo=timezone.utc)
    binding = SourceBinding(
        source_id="connector-a",
        record_id="record-1",
        snapshot="synthetic-dev",
        payload_sha256="a" * 64,
    )
    receipt = SourceReceipt(
        receipt_id="receipt-1",
        binding=binding,
        verifier_id="claimed-verifier",
        method="manual_review",
        proof_ref="review-record-1",
        reported_outcome="verified",
        checked_at=now,
        valid_until=now + timedelta(hours=1),
    )
    return now, binding, receipt


@pytest.mark.parametrize("method", ["signature", "authenticated_connector", "manual_review"])
def test_well_formed_self_claim_never_establishes_trust(method):
    now, binding, receipt = fixture()
    receipt.method = method
    result = preflight_receipt(receipt, binding, now=now)
    assert result.eligible_for_verification
    assert result.authenticated is None and result.authoritative is None
    assert result.reasons == ["trusted_verifier_and_revocation_check_unavailable"]
    assert not result.changes_approval


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_id", "another-source"),
        ("record_id", "another-record"),
        ("snapshot", "another-snapshot"),
        ("payload_sha256", "b" * 64),
    ],
)
def test_receipt_cannot_be_reused_for_other_records(field, value):
    now, binding, receipt = fixture()
    expected = binding.model_copy(update={field: value})
    result = preflight_receipt(receipt, expected, now=now)
    assert not result.eligible_for_verification
    assert "record_binding_mismatch" in result.reasons


@pytest.mark.parametrize("seconds", [-1, 3600])
def test_future_and_expired_receipts_are_blocked(seconds):
    now, binding, receipt = fixture()
    result = preflight_receipt(receipt, binding, now=now + timedelta(seconds=seconds))
    assert not result.eligible_for_verification
    assert "outside_validity_interval" in result.reasons


def test_identity_receipt_does_not_grant_authority():
    now, binding, receipt = fixture()
    authority = AuthorityScope(
        policy_ref="policy-1",
        subject="release-1",
        predicate="visibility",
        scope={"platform": "android"},
    )
    result = preflight_receipt(receipt, binding, now=now, requested_authority=authority)
    assert not result.eligible_for_verification
    receipt.authority = authority
    result = preflight_receipt(receipt, binding, now=now, requested_authority=authority)
    assert result.eligible_for_verification and result.authoritative is None
    other = authority.model_copy(update={"scope": {"platform": "ios"}})
    assert not preflight_receipt(
        receipt, binding, now=now, requested_authority=other
    ).eligible_for_verification


@pytest.mark.parametrize("outcome", ["rejected", "unknown"])
def test_reported_failures_remain_untrusted(outcome):
    now, binding, receipt = fixture()
    receipt.reported_outcome = outcome
    result = preflight_receipt(receipt, binding, now=now)
    assert not result.eligible_for_verification
    assert result.authenticated is None


def test_missing_receipt_is_unknown():
    now, binding, _ = fixture()
    assert preflight_receipt(None, binding, now=now).reasons == ["missing_receipt"]


def test_invalid_contract_is_rejected():
    now, binding, receipt = fixture()
    for update in (
        {"verifier_id": " "},
        {"checked_at": now.replace(tzinfo=None)},
        {"valid_until": now},
        {"authenticated": True},
    ):
        with pytest.raises(ValidationError):
            SourceReceipt.model_validate({**receipt.model_dump(), **update})
    with pytest.raises(ValidationError):
        SourceBinding.model_validate({**binding.model_dump(), "payload_sha256": "not-a-hash"})
