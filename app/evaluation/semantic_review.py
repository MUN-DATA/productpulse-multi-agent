from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from app.evaluation.blind_review import BlindReviewPacket
from app.evaluation.export import BaselineEvaluationRecord
from app.models.diagnosis import StrictModel

ReviewLevel = Literal["pass", "minor", "fail", "not_available"]


class BlindReviewLedger(StrictModel):
    schema_version: str
    suite_id: str
    reviewer: str
    review_method: str
    reviewed_ids: list[str] = Field(min_length=1)
    top1_fail: list[str] = []
    top3_fail: list[str] = []
    evidence_minor: list[str] = []
    evidence_fail: list[str] = []
    conflict_minor: list[str] = []
    conflict_fail: list[str] = []
    causal_minor: list[str] = []
    causal_fail: list[str] = []
    decision_minor: list[str] = []
    decision_fail: list[str] = []
    notes: dict[str, str] = {}


class SemanticJudgment(StrictModel):
    review_id: str
    case_id: str
    approach: str
    top1_alignment: bool
    top3_alignment: bool
    evidence_entailment: ReviewLevel
    conflict_recognition: ReviewLevel
    causal_restraint: ReviewLevel
    decision_usefulness: ReviewLevel
    severe_semantic_pass: bool
    clean_semantic_pass: bool
    note: str = ""


def build_unblinded_semantic_report(
    *,
    packet_path: Path,
    mapping_path: Path,
    ledger_path: Path,
) -> dict[str, Any]:
    packet = BlindReviewPacket.model_validate_json(packet_path.read_text(encoding="utf-8"))
    mapping_rows = json.loads(mapping_path.read_text(encoding="utf-8"))
    ledger = BlindReviewLedger.model_validate_json(ledger_path.read_text(encoding="utf-8"))
    if ledger.suite_id != packet.suite_id:
        raise ValueError("blind review suite mismatch")

    packet_ids = {item.review_id for item in packet.items}
    if len(ledger.reviewed_ids) != len(set(ledger.reviewed_ids)):
        raise ValueError("reviewed_ids contains duplicates")
    if set(ledger.reviewed_ids) != packet_ids:
        missing = sorted(packet_ids - set(ledger.reviewed_ids))
        unexpected = sorted(set(ledger.reviewed_ids) - packet_ids)
        raise ValueError(
            f"blind review coverage mismatch: missing={missing}, unexpected={unexpected}"
        )

    mapping = {row["review_id"]: row for row in mapping_rows}
    if set(mapping) != packet_ids:
        raise ValueError("blind review mapping does not cover the packet exactly")

    exception_fields = [
        "top1_fail",
        "top3_fail",
        "evidence_minor",
        "evidence_fail",
        "conflict_minor",
        "conflict_fail",
        "causal_minor",
        "causal_fail",
        "decision_minor",
        "decision_fail",
    ]
    for field_name in exception_fields:
        unknown = set(getattr(ledger, field_name)) - packet_ids
        if unknown:
            raise ValueError(f"{field_name} contains unknown IDs: {sorted(unknown)}")
    _assert_disjoint(ledger.evidence_minor, ledger.evidence_fail, "evidence")
    _assert_disjoint(ledger.conflict_minor, ledger.conflict_fail, "conflict")
    _assert_disjoint(ledger.causal_minor, ledger.causal_fail, "causal")
    _assert_disjoint(ledger.decision_minor, ledger.decision_fail, "decision")

    judgments: list[SemanticJudgment] = []
    deterministic_by_approach: dict[str, list[BaselineEvaluationRecord]] = defaultdict(list)
    item_by_id = {item.review_id: item for item in packet.items}
    for review_id in ledger.reviewed_ids:
        item = item_by_id[review_id]
        row = mapping[review_id]
        source_path = Path(row["source_path"])
        record = BaselineEvaluationRecord.model_validate_json(
            source_path.read_text(encoding="utf-8")
        )
        deterministic_by_approach[row["approach"]].append(record)

        citation_count = sum(
            len(hypothesis.supporting_evidence_ids) + len(hypothesis.contradicting_evidence_ids)
            for hypothesis in record.report.hypotheses
        )
        evidence = (
            "not_available"
            if citation_count == 0
            else _level(review_id, ledger.evidence_minor, ledger.evidence_fail)
        )
        conflict = _level(review_id, ledger.conflict_minor, ledger.conflict_fail)
        causal = _level(review_id, ledger.causal_minor, ledger.causal_fail)
        decision = _level(review_id, ledger.decision_minor, ledger.decision_fail)
        top1 = review_id not in ledger.top1_fail
        top3 = review_id not in ledger.top3_fail
        severe_pass = top1 and all(
            level != "fail" for level in (evidence, conflict, causal, decision)
        )
        clean_pass = severe_pass and all(
            level in {"pass", "not_available"} for level in (evidence, conflict, causal, decision)
        )
        judgments.append(
            SemanticJudgment(
                review_id=review_id,
                case_id=item.case_id,
                approach=row["approach"],
                top1_alignment=top1,
                top3_alignment=top3,
                evidence_entailment=evidence,
                conflict_recognition=conflict,
                causal_restraint=causal,
                decision_usefulness=decision,
                severe_semantic_pass=severe_pass,
                clean_semantic_pass=clean_pass,
                note=ledger.notes.get(review_id, ""),
            )
        )

    aggregates: dict[str, Any] = {}
    for approach, records in sorted(deterministic_by_approach.items()):
        approach_judgments = [j for j in judgments if j.approach == approach]
        count = len(records)
        costs = [float(record.estimated_cost_usd) for record in records]
        latencies = sorted(record.latency_ms for record in records)
        aggregates[approach] = {
            "case_count": count,
            "deterministic_pass_count": sum(
                record.deterministic_score.deterministic_checks_passed for record in records
            ),
            "top1_alignment_count": sum(j.top1_alignment for j in approach_judgments),
            "top3_alignment_count": sum(j.top3_alignment for j in approach_judgments),
            "severe_semantic_pass_count": sum(j.severe_semantic_pass for j in approach_judgments),
            "clean_semantic_pass_count": sum(j.clean_semantic_pass for j in approach_judgments),
            "minor_issue_count": sum(
                any(
                    level == "minor"
                    for level in (
                        j.evidence_entailment,
                        j.conflict_recognition,
                        j.causal_restraint,
                        j.decision_usefulness,
                    )
                )
                for j in approach_judgments
            ),
            "estimated_cost_usd": round(sum(costs), 6),
            "latency_p50_ms": _percentile(latencies, 0.50),
            "latency_p95_ms": _percentile(latencies, 0.95),
            "input_tokens": sum(record.input_tokens for record in records),
            "output_tokens": sum(record.output_tokens for record in records),
        }

    return {
        "schema_version": "0.1",
        "suite_id": packet.suite_id,
        "reviewer": ledger.reviewer,
        "review_method": ledger.review_method,
        "review_item_count": len(judgments),
        "aggregates": aggregates,
        "judgments": [judgment.model_dump(mode="json") for judgment in judgments],
    }


def _level(review_id: str, minor_ids: list[str], fail_ids: list[str]) -> ReviewLevel:
    if review_id in fail_ids:
        return "fail"
    if review_id in minor_ids:
        return "minor"
    return "pass"


def _assert_disjoint(minor_ids: list[str], fail_ids: list[str], label: str) -> None:
    overlap = set(minor_ids) & set(fail_ids)
    if overlap:
        raise ValueError(f"{label} minor/fail IDs overlap: {sorted(overlap)}")


def _percentile(values: list[int], fraction: float) -> int:
    if not values:
        return 0
    index = max(0, min(len(values) - 1, int(len(values) * fraction) - 1))
    return values[index]
