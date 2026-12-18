"""Read-only binding checks on PP-G-001 synthetic development data."""

from datetime import timedelta

import pytest
from psycopg import sql

from app.analytics.source_attestation import SourceReceipt
from app.config import Settings
from app.db import runtime_connection
from app.repositories.source_binding import SOURCES, SourceBindingRepository


@pytest.mark.parametrize("source_id", list(SOURCES))
def test_live_binding_does_not_authenticate_declared_receipt(source_id):
    settings = Settings.from_env()
    table, key = SOURCES[source_id]
    with runtime_connection(settings) as connection:
        record_id = connection.execute(
            sql.SQL(
                "SELECT {} FROM runtime.{} WHERE data_snapshot_version = %s ORDER BY {} LIMIT 1"
            ).format(sql.Identifier(key), sql.Identifier(table), sql.Identifier(key)),
            ("synthetic-v0.1-pp-g-001",),
        ).fetchone()[0]
    repository = SourceBindingRepository(settings)
    inv = "investigation:pp-g-001"
    observation = repository.observe(inv, source_id, record_id)
    assert observation.binding.snapshot == "synthetic-v0.1-pp-g-001"
    assert observation.external_source_authenticated is None
    receipt = SourceReceipt(
        receipt_id="synthetic-test-claim",
        binding=observation.binding,
        verifier_id="unverified-test-sender",
        method="authenticated_connector",
        proof_ref="test-placeholder-not-a-real-proof",
        reported_outcome="verified",
        checked_at=observation.observed_at,
        valid_until=observation.observed_at + timedelta(hours=1),
    )
    matched = repository.check_receipt(inv, source_id, record_id, receipt)
    assert matched.preflight.eligible_for_verification
    assert matched.preflight.authenticated is None
    assert matched.preflight.authoritative is None
    receipt.binding = receipt.binding.model_copy(update={"payload_sha256": "0" * 64})
    forged = repository.check_receipt(inv, source_id, record_id, receipt)
    assert not forged.preflight.eligible_for_verification
    assert "record_binding_mismatch" in forged.preflight.reasons
    with pytest.raises(LookupError):
        repository.observe("investigation:pp-g-003", source_id, record_id)
