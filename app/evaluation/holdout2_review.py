from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, List

from app.evaluation.holdout2_scoring import Holdout2RunRecord
from app.models.diagnosis import StrictModel


class Holdout2ReviewItem(StrictModel):
    review_id: str
    case_id: str
    repetition: int
    output_status: str
    governed_final_output: dict[str, Any] | None
    raw_structured_output: dict[str, Any] | None = None
    raw_model_projection: dict[str, Any] | None = None
    pre_governance_output: dict[str, Any] | None = None
    provider_raw_outputs: List[str] = []
    stage_scores: List[dict] = []
    governance_events: List[dict] = []
    review_limitations: List[str] = []
    rubric: List[str]


class Holdout2ReviewPacket(StrictModel):
    schema_version: str
    suite_id: str
    reviewer_identity_hidden: bool
    approach_identity_hidden: bool
    items: List[Holdout2ReviewItem]


class Holdout2ReviewMapping(StrictModel):
    review_id: str
    run_id: str
    approach: str
    case_id: str
    repetition: int
    source_path: str


def build_holdout2_review_packet(
    record_paths: list[Path],
    *,
    salt: str,
) -> tuple[Holdout2ReviewPacket, list[Holdout2ReviewMapping]]:
    if not salt:
        raise ValueError("PP-H2 blind-review salt must not be empty")
    items: list[Holdout2ReviewItem] = []
    mapping: list[Holdout2ReviewMapping] = []
    seen: set[str] = set()
    for path in record_paths:
        record = Holdout2RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
        if record.run_id in seen:
            raise ValueError(f"duplicate PP-H2 run: {record.run_id}")
        seen.add(record.run_id)
        digest = hashlib.sha256(f"{salt}:{record.run_id}".encode()).hexdigest()[:20]
        review_id = f"h2-blind-{digest}"
        items.append(
            Holdout2ReviewItem(
                review_id=review_id,
                case_id=record.case_id,
                repetition=record.repetition,
                output_status=record.status,
                governed_final_output=(
                    record.governed_final_output.model_dump(mode="json")
                    if record.governed_final_output
                    else None
                ),
                raw_structured_output=record.raw_structured_output,
                raw_model_projection=(
                    record.raw_model_output.model_dump(mode="json")
                    if record.raw_model_output
                    else None
                ),
                pre_governance_output=(
                    record.pre_governance_output.model_dump(mode="json")
                    if record.pre_governance_output
                    else None
                ),
                provider_raw_outputs=[row["raw_output"] for row in record.provider_outputs],
                stage_scores=[row.model_dump(mode="json") for row in record.stage_scores],
                governance_events=record.governance_events,
                review_limitations=[
                    "Approach labels hidden; schema/content may reveal the processing strategy.",
                    "action_ready is advisory, not a model approval decision. "
                    "Unassessable HITL is N/A.",
                    "Not independent human blind review without an independent reviewer.",
                    "Score raw/pre/final separately; "
                    "do not attribute deterministic repair to orchestration.",
                ],
                rubric=[
                    "top1_semantic_alignment",
                    "top3_semantic_alignment",
                    "evidence_entailment_and_role",
                    "conflict_and_gap_recognition",
                    "causal_restraint",
                    "decision_usefulness",
                ],
            )
        )
        mapping.append(
            Holdout2ReviewMapping(
                review_id=review_id,
                run_id=record.run_id,
                approach=record.approach,
                case_id=record.case_id,
                repetition=record.repetition,
                source_path=str(path),
            )
        )
    items.sort(key=lambda item: item.review_id)
    mapping.sort(key=lambda item: item.review_id)
    return (
        Holdout2ReviewPacket(
            schema_version="0.2",
            suite_id="productpulse-independent-holdout-pp-h2",
            reviewer_identity_hidden=True,
            approach_identity_hidden=True,
            items=items,
        ),
        mapping,
    )
