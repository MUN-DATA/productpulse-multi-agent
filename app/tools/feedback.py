from __future__ import annotations

from collections import defaultdict
from typing import Any, DefaultDict, Dict, List

from app.models.evidence import EvidenceEnvelope, EvidenceKind, SourceType
from app.repositories.feedback import FeedbackRepository


class FeedbackTool:
    def __init__(self, repository: FeedbackRepository) -> None:
        self._repository = repository

    def investigate(self, investigation_id: str) -> List[EvidenceEnvelope]:
        rows = self._repository.list_for_investigation(investigation_id)
        groups: DefaultDict[str, List[Dict[str, Any]]] = defaultdict(list)
        for row in rows:
            groups[row["dedup_group"]].append(row)

        evidence = []
        for evidence_id, group in sorted(groups.items()):
            platforms = sorted({row["platform"] for row in group if row["platform"]})
            versions = sorted({row["app_version"] for row in group if row["app_version"]})
            regions = sorted({row["region"] for row in group if row["region"]})
            limitations = sorted(
                {limitation for row in group for limitation in row["limitations"]}
            )
            topics = sorted({row["topic"] for row in group})
            evidence.append(
                EvidenceEnvelope(
                    evidence_id=evidence_id,
                    source_type=SourceType.feedback,
                    source_record_ids=[row["feedback_id"] for row in group],
                    observed_start=min(row["observed_at"] for row in group),
                    observed_end=max(row["observed_at"] for row in group),
                    collected_at=max(row["collected_at"] for row in group),
                    scope={
                        "platforms": platforms or None,
                        "app_versions": versions or None,
                        "regions": regions or None,
                        "devices": None,
                        "user_groups": None,
                    },
                    summary=(
                        f"{len(group)} synthetic feedback record(s) in topic(s): "
                        f"{', '.join(topics)}"
                    ),
                    evidence_kind=EvidenceKind.user_report,
                    provenance={
                        "tool": "feedback_tool",
                        "query": {"investigation_id": investigation_id},
                        "data_snapshot_version": group[0]["data_snapshot_version"],
                        "retrieval_version": "v0.1",
                    },
                    limitations=limitations,
                )
            )
        return evidence
