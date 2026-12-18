from __future__ import annotations

from enum import Enum

from app.models.diagnosis import RootCauseHypothesis, ScopeDimension, StrictModel
from app.models.evidence import EvidenceEnvelope, EvidenceKind


class EvidenceCitationRole(str, Enum):
    support = "support"
    contradict = "contradict"
    scope_gap = "scope_gap"


class EvidenceRoleCorrection(StrictModel):
    hypothesis_id: str
    evidence_id: str
    original_role: EvidenceCitationRole
    corrected_role: EvidenceCitationRole
    reason_code: str


def normalize_supporting_evidence_roles(
    hypotheses: list[RootCauseHypothesis],
    evidence: list[EvidenceEnvelope],
    affected_scope: list[ScopeDimension] | None = None,
) -> tuple[list[RootCauseHypothesis], list[EvidenceRoleCorrection]]:
    """Keep counter-evidence out of positive-support citations.

    A counter signal in the same scope is contradictory. A counter signal outside
    the affected scope establishes non-reproduction or a scope boundary instead.
    Neither may remain positive support, and every correction is auditable.
    """

    counter_by_id = {
        item.evidence_id: item
        for item in evidence
        if item.evidence_kind == EvidenceKind.counter_evidence
    }
    normalized: list[RootCauseHypothesis] = []
    corrections: list[EvidenceRoleCorrection] = []
    for hypothesis in hypotheses:
        misplaced = [
            evidence_id
            for evidence_id in hypothesis.supporting_evidence_ids
            if evidence_id in counter_by_id
        ]
        if not misplaced:
            normalized.append(hypothesis)
            continue
        normalized.append(
            hypothesis.model_copy(
                update={
                    "supporting_evidence_ids": [
                        evidence_id
                        for evidence_id in hypothesis.supporting_evidence_ids
                        if evidence_id not in counter_by_id
                    ]
                }
            )
        )
        for evidence_id in misplaced:
            corrected_role = (
                EvidenceCitationRole.scope_gap
                if _has_disjoint_scope(counter_by_id[evidence_id], affected_scope or [])
                else EvidenceCitationRole.contradict
            )
            if corrected_role == EvidenceCitationRole.contradict:
                current = normalized[-1]
                normalized[-1] = current.model_copy(
                    update={
                        "contradicting_evidence_ids": list(
                            dict.fromkeys(
                                [*current.contradicting_evidence_ids, evidence_id]
                            )
                        )
                    }
                )
            corrections.append(
                EvidenceRoleCorrection(
                    hypothesis_id=hypothesis.hypothesis_id,
                    evidence_id=evidence_id,
                    original_role=EvidenceCitationRole.support,
                    corrected_role=corrected_role,
                    reason_code="counter_evidence_cannot_be_positive_support",
                )
            )
    return normalized, corrections


def assert_no_counter_evidence_support(
    hypotheses: list[RootCauseHypothesis],
    evidence: list[EvidenceEnvelope],
) -> None:
    _, corrections = normalize_supporting_evidence_roles(hypotheses, evidence)
    if corrections:
        details = [
            f"{item.hypothesis_id}:{item.evidence_id}" for item in corrections
        ]
        raise ValueError(
            "Counter-evidence cannot be cited as positive support: "
            f"{sorted(details)}"
        )


def _has_disjoint_scope(
    evidence: EvidenceEnvelope,
    affected_scope: list[ScopeDimension],
) -> bool:
    expected = {
        _normalize_dimension(item.name): {str(value).lower() for value in item.values}
        for item in affected_scope
    }
    actual = {
        _normalize_dimension(name): {
            str(item).lower() for item in (value if isinstance(value, list) else [value])
        }
        for name, value in evidence.scope.items()
    }
    return any(
        expected[name].isdisjoint(actual[name])
        for name in set(expected) & set(actual)
        if expected[name] and actual[name]
    )


def _normalize_dimension(name: str) -> str:
    normalized = name.strip().lower()
    return normalized[:-1] if normalized.endswith("s") else normalized
