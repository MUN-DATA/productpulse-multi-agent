"""Opt-in deterministic review of tool-attested facts, not natural-language extraction.

Trust flags and completeness must be supplied by a repository/tool adapter or a human,
never by an LLM. No causal inference, role rewriting, approval or persistence occurs here.
"""

from datetime import datetime
from typing import Literal

from pydantic import Field, StrictBool, StrictInt, model_validator

from app.models.diagnosis import StrictModel
from app.models.evidence import EvidenceEnvelope


class ClaimScope(StrictModel):
    scope: dict[str, str] = Field(min_length=1)
    start: datetime
    end: datetime

    @model_validator(mode="after")
    def validate_window(self):
        if self.start.utcoffset() is None or self.end.utcoffset() is None or self.end < self.start:
            raise ValueError("ordered timezone-aware window required")
        return self


class StateClaim(ClaimScope):
    kind: Literal["state"] = "state"
    subject: str = Field(min_length=1)
    predicate: str = Field(min_length=1)
    expected: str = Field(min_length=1)
    exclusive_values: list[str] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_values(self):
        if len(set(self.exclusive_values)) != len(self.exclusive_values):
            raise ValueError("duplicate state value")
        if self.expected not in self.exclusive_values:
            raise ValueError("expected state outside declared exclusive domain")
        return self


class StateFact(StrictModel):
    evidence_id: str
    record_ids: list[str] = Field(min_length=1)
    subject: str
    predicate: str
    value: str
    authenticated: StrictBool | None
    applicable: StrictBool | None
    authoritative: StrictBool | None


class AbsenceClaim(ClaimScope):
    kind: Literal["absence"] = "absence"
    subject: str = Field(min_length=1)
    event: str = Field(min_length=1)


class LedgerFact(StrictModel):
    evidence_id: str
    record_ids: list[str] = Field(min_length=1)
    subject: str
    event: str
    count: StrictInt = Field(ge=0)
    authenticated: StrictBool | None
    exhaustive: StrictBool | None
    finalized: StrictBool | None


class StructuredDecision(StrictModel):
    label: Literal["supported", "refuted", "insufficient"]
    reason: str
    evidence_ids: list[str]
    excluded_ids: list[str]
    method: Literal["tool_attested_deterministic"] = "tool_attested_deterministic"
    requires_source_review: Literal[True] = True
    changes_approval: Literal[False] = False


def validate_references(facts, evidence):
    if len(facts) > 64:
        raise ValueError("at most 64 structured facts")
    by_id = {e.evidence_id: e for e in evidence}
    if len(by_id) != len(evidence):
        raise ValueError("duplicate evidence ID")
    for fact in facts:
        e = by_id.get(fact.evidence_id)
        if e is None or not set(fact.record_ids).issubset(e.source_record_ids):
            raise ValueError("untraceable structured fact")
    return by_id


def covers(claim, evidence):
    return (
        evidence.observed_start.utcoffset() is not None
        and evidence.observed_end.utcoffset() is not None
        and evidence.observed_start <= claim.start <= claim.end <= evidence.observed_end
        # Conservative exact scope; no implicit widening to a different population.
        and evidence.scope == claim.scope
    )


def result(label, reason, used, excluded):
    return StructuredDecision(
        label=label,
        reason=reason,
        evidence_ids=sorted(set(used)),
        excluded_ids=sorted(set(excluded)),
    )


def review_state(claim: StateClaim, facts: list[StateFact], evidence: list[EvidenceEnvelope]):
    by_id = validate_references(facts, evidence)
    values, used, excluded = set(), [], []
    unresolved = False
    for fact in facts:
        if (fact.subject, fact.predicate) != (claim.subject, claim.predicate):
            excluded.append(fact.evidence_id)
            continue
        flags = (fact.authenticated, fact.applicable, fact.authoritative)
        if False in flags:
            excluded.append(fact.evidence_id)
            continue
        if None in flags or not covers(claim, by_id[fact.evidence_id]):
            unresolved = True
            used.append(fact.evidence_id)
            continue
        if fact.value not in claim.exclusive_values:
            unresolved = True
        else:
            values.add(fact.value)
        used.append(fact.evidence_id)
    if unresolved:
        return result("insufficient", "unresolved_trust_scope_or_state", used, excluded)
    if not values:
        return result("insufficient", "no_applicable_authoritative_fact", used, excluded)
    if len(values) != 1:
        return result("insufficient", "conflicting_authoritative_facts", used, excluded)
    return result(
        "supported" if claim.expected in values else "refuted",
        "resolved_exclusive_state",
        used,
        excluded,
    )


def review_absence(claim: AbsenceClaim, facts: list[LedgerFact], evidence: list[EvidenceEnvelope]):
    by_id = validate_references(facts, evidence)
    eligible, excluded = [], []
    for fact in facts:
        if (fact.subject, fact.event) != (
            claim.subject,
            claim.event,
        ) or fact.authenticated is False:
            excluded.append(fact.evidence_id)
            continue
        if fact.authenticated is not True or not covers(claim, by_id[fact.evidence_id]):
            return result(
                "insufficient", "unresolved_ledger_scope_or_trust", [fact.evidence_id], excluded
            )
        eligible.append(fact)
    used = [f.evidence_id for f in eligible]
    # Mixed ledgers are deliberately not merged without a common snapshot contract.
    if len(eligible) != 1:
        return result("insufficient", "requires_one_scoped_ledger", used, excluded)
    fact = eligible[0]
    if fact.count > 0:
        return result("refuted", "observed_event", used, excluded)
    if fact.exhaustive is True and fact.finalized is True:
        return result("supported", "finalized_exhaustive_zero", used, excluded)
    return result("insufficient", "zero_without_complete_collection", used, excluded)
