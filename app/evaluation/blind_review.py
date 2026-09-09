from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List

from pydantic import Field

from app.evaluation.export import BaselineEvaluationRecord
from app.models.diagnosis import StrictModel


class BlindReviewItem(StrictModel):
    review_id: str
    case_id: str
    report: Dict[str, Any]
    rubric: List[str]


class BlindReviewPacket(StrictModel):
    suite_id: str
    items: List[BlindReviewItem] = Field(min_length=1)


class BlindReviewMapping(StrictModel):
    review_id: str
    run_id: str
    approach: str
    source_path: str


def build_blind_review_packet(
    record_paths: List[Path],
    *,
    salt: str,
    suite_id: str = "productpulse-phase5-core",
) -> tuple[BlindReviewPacket, List[BlindReviewMapping]]:
    if not salt:
        raise ValueError("blind review salt must not be empty")
    items: List[BlindReviewItem] = []
    mappings: List[BlindReviewMapping] = []
    seen_runs: set[str] = set()
    for path in record_paths:
        record = BaselineEvaluationRecord.model_validate_json(
            path.read_text(encoding="utf-8")
        )
        if record.run_id in seen_runs:
            raise ValueError(f"duplicate run in blind packet: {record.run_id}")
        seen_runs.add(record.run_id)
        digest = hashlib.sha256(f"{salt}:{record.run_id}".encode()).hexdigest()[:16]
        review_id = f"blind-{digest}"
        items.append(
            BlindReviewItem(
                review_id=review_id,
                case_id=record.deterministic_score.case_id,
                report=record.report.model_dump(mode="json"),
                rubric=list(record.deterministic_score.semantic_review_fields),
            )
        )
        mappings.append(
            BlindReviewMapping(
                review_id=review_id,
                run_id=record.run_id,
                approach=record.approach,
                source_path=str(path),
            )
        )
    items.sort(key=lambda item: item.review_id)
    mappings.sort(key=lambda item: item.review_id)
    return BlindReviewPacket(suite_id=suite_id, items=items), mappings
