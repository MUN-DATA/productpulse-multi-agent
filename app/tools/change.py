from __future__ import annotations

from typing import List

from app.models.evidence import EvidenceEnvelope, EvidenceKind, SourceType
from app.repositories.change import ChangeRepository


class ChangeTool:
    def __init__(self, repository: ChangeRepository) -> None:
        self._repository = repository

    def investigate(self, investigation_id: str) -> List[EvidenceEnvelope]:
        rows = self._repository.list_for_investigation(investigation_id)
        return [
            EvidenceEnvelope(
                evidence_id=row["change_id"],
                source_type=SourceType.change,
                source_record_ids=[row["change_id"]],
                observed_start=row["effective_at"],
                observed_end=row["effective_at"],
                collected_at=row["collected_at"],
                scope={
                    "platforms": row["platforms"] or None,
                    "app_versions": row["app_versions"] or None,
                    "regions": row["regions"] or None,
                    "exposure_rule": row["exposure_rule"],
                },
                summary=row["summary"],
                evidence_kind=EvidenceKind.change_record,
                provenance={
                    "tool": "change_tool",
                    "query": {"investigation_id": investigation_id},
                    "data_snapshot_version": row["data_snapshot_version"],
                    "change_record_version": "v0.1",
                },
                limitations=list(row["limitations"]),
            )
            for row in rows
        ]
