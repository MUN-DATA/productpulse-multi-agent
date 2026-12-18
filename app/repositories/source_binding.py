"""Read live runtime records for binding checks, never external-source authentication."""

import hashlib
from datetime import datetime
from typing import Literal

from psycopg import sql
from psycopg.rows import dict_row

from app.analytics.source_attestation import (
    AuthorityScope,
    ReceiptPreflight,
    SourceBinding,
    SourceReceipt,
    preflight_receipt,
)
from app.config import Settings
from app.db import runtime_connection
from app.models.diagnosis import StrictModel

SOURCES = {
    "productpulse:runtime:change_records": ("change_records", "change_id"),
    "productpulse:runtime:feedback_items": ("feedback_items", "feedback_id"),
    "productpulse:runtime:product_events": ("product_events", "event_id"),
}


class BindingObservation(StrictModel):
    investigation_id: str
    binding: SourceBinding
    observed_at: datetime
    database_role: Literal["productpulse_runtime_reader"]
    canonicalization: Literal["postgres-jsonb-text-utf8-v1"] = "postgres-jsonb-text-utf8-v1"
    external_source_authenticated: None = None
    source_authoritative: None = None


class BindingCheck(StrictModel):
    observation: BindingObservation
    preflight: ReceiptPreflight


class SourceBindingRepository:
    def __init__(self, settings: Settings):
        if settings.runtime_role != "productpulse_runtime_reader":
            raise ValueError("source binding requires the runtime reader role")
        self.settings = settings

    def observe(self, investigation_id: str, source_id: str, record_id: str) -> BindingObservation:
        if source_id not in SOURCES:
            raise ValueError("unsupported runtime source")
        table, key = SOURCES[source_id]
        with runtime_connection(self.settings) as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    sql.SQL("""
                        SELECT to_jsonb(r)::text AS payload,
                               r.data_snapshot_version AS snapshot,
                               statement_timestamp() AS observed_at,
                               current_user AS database_role,
                               current_setting('transaction_read_only') AS read_only
                        FROM runtime.{} r JOIN runtime.investigations i
                          ON r.data_snapshot_version = i.data_snapshot_version
                        WHERE i.investigation_id = %s AND r.{} = %s
                    """).format(sql.Identifier(table), sql.Identifier(key)),
                    (investigation_id, record_id),
                )
                row = cursor.fetchone()
        if row is None:
            raise LookupError("record not found in investigation snapshot")
        if row["database_role"] != "productpulse_runtime_reader" or row["read_only"] != "on":
            raise ValueError("unexpected database trust boundary")
        return BindingObservation(
            investigation_id=investigation_id,
            binding=SourceBinding(
                source_id=source_id,
                record_id=record_id,
                snapshot=row["snapshot"],
                payload_sha256=hashlib.sha256(row["payload"].encode("utf-8")).hexdigest(),
            ),
            observed_at=row["observed_at"],
            database_role=row["database_role"],
        )

    def check_receipt(
        self,
        investigation_id: str,
        source_id: str,
        record_id: str,
        receipt: SourceReceipt | None,
        *,
        requested_authority: AuthorityScope | None = None,
    ) -> BindingCheck:
        # The expected binding is fetched independently; never accept the receipt's hash.
        observation = self.observe(investigation_id, source_id, record_id)
        return BindingCheck(
            observation=observation,
            preflight=preflight_receipt(
                receipt,
                observation.binding,
                now=observation.observed_at,
                requested_authority=requested_authority,
            ),
        )
