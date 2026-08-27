from __future__ import annotations

from typing import List

from app.analytics.metrics import compare_rates
from app.models.evidence import EvidenceEnvelope, EvidenceKind, SourceType
from app.repositories.behavior import BehaviorRepository


class BehaviorTool:
    def __init__(self, repository: BehaviorRepository) -> None:
        self._repository = repository

    def investigate(self, investigation_id: str) -> List[EvidenceEnvelope]:
        rows = self._repository.list_for_investigation(investigation_id)
        evidence = []
        for row in rows:
            calculated = compare_rates(
                row["numerator"],
                row["denominator"],
                row["comparison_numerator"],
                row["comparison_denominator"],
            )
            stored = (
                row["metric_value"],
                row["comparison_value"],
                row["delta_absolute"],
                row["delta_relative"],
            )
            expected = (
                calculated.observed,
                calculated.comparison,
                calculated.delta_absolute,
                calculated.delta_relative,
            )
            if stored != expected:
                raise ValueError(
                    f"Stored metric values do not match deterministic calculation: "
                    f"{row['observation_id']}"
                )
            kind = (
                EvidenceKind.counter_evidence
                if row["analysis_kind"] == "counter"
                else EvidenceKind.aggregate
            )
            summary = (
                f"{row['metric_key']}: observed={calculated.observed}, "
                f"comparison={calculated.comparison}, "
                f"relative_delta={calculated.delta_relative}"
            )
            evidence.append(
                EvidenceEnvelope(
                    evidence_id=row["observation_id"],
                    source_type=SourceType.behavior,
                    source_record_ids=[row["observation_id"]],
                    observed_start=row["observed_start"],
                    observed_end=row["observed_end"],
                    collected_at=row["collected_at"],
                    scope=row["segment"],
                    summary=summary,
                    evidence_kind=kind,
                    provenance={
                        "tool": "behavior_tool",
                        "query": {"investigation_id": investigation_id},
                        "data_snapshot_version": row["data_snapshot_version"],
                        "metric_definition_version": "v0.1",
                        "observed_numerator_event": row["numerator_event"],
                        "comparison_numerator_event": row["comparison_numerator_event"],
                        "denominator_event": row["denominator_event"],
                    },
                    limitations=list(row["limitations"]),
                )
            )
        return evidence
