from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.analytics.structured_review import (
    AbsenceClaim,
    LedgerFact,
    StateClaim,
    StateFact,
    review_absence,
    review_state,
)
from app.models.evidence import EvidenceEnvelope


def fixture():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    evidence = [
        EvidenceEnvelope(
            evidence_id=name,
            source_type="change",
            source_record_ids=[name + "-record"],
            observed_start=now,
            observed_end=now + timedelta(hours=1),
            collected_at=now,
            scope={"cohort": "target"},
            summary="Synthetic source payload",
            evidence_kind="fact",
            provenance={},
            limitations=[],
        )
        for name in ("first", "second")
    ]
    claim = StateClaim(
        subject="object",
        predicate="visibility",
        expected="public",
        exclusive_values=["public", "private"],
        scope={"cohort": "target"},
        start=now,
        end=now + timedelta(hours=1),
    )
    facts = [
        StateFact(
            evidence_id=e.evidence_id,
            record_ids=e.source_record_ids,
            subject="object",
            predicate="visibility",
            value=value,
            authenticated=auth,
            applicable=True,
            authoritative=True,
        )
        for e, value, auth in zip(evidence, ["public", "private"], [True, False])
    ]
    return claim, facts, evidence


def test_authentication_flip_changes_result_without_text_or_order_dependence():
    claim, facts, evidence = fixture()
    assert review_state(claim, facts, evidence).label == "supported"
    facts[0].authenticated, facts[1].authenticated = False, True
    assert review_state(claim, facts, evidence).label == "refuted"
    assert review_state(claim, facts[::-1], evidence[::-1]) == review_state(claim, facts, evidence)


@pytest.mark.parametrize("field", ["applicable", "authoritative"])
def test_rule_and_source_selection_are_explicit(field):
    claim, facts, evidence = fixture()
    facts[1].authenticated = True
    setattr(facts[0], field, False)
    assert review_state(claim, facts, evidence).label == "refuted"
    setattr(facts[0], field, True)
    setattr(facts[1], field, False)
    assert review_state(claim, facts, evidence).label == "supported"


def test_unresolved_authority_is_not_silently_ignored():
    claim, facts, evidence = fixture()
    facts[1].authenticated = None
    assert review_state(claim, facts, evidence).label == "insufficient"
    facts[1].authenticated = True
    assert review_state(claim, facts, evidence).reason == "conflicting_authoritative_facts"


def test_scope_and_time_mismatch_abstain():
    claim, facts, evidence = fixture()
    evidence[0].scope = {"cohort": "other"}
    assert review_state(claim, facts, evidence).label == "insufficient"
    evidence[0].scope = claim.scope
    evidence[0].observed_end = claim.start
    assert review_state(claim, facts, evidence).label == "insufficient"


def test_missing_records_and_string_booleans_are_rejected():
    claim, facts, evidence = fixture()
    with pytest.raises(ValidationError):
        StateFact.model_validate({**facts[0].model_dump(), "authenticated": "true"})
    facts[0].record_ids = ["invented"]
    with pytest.raises(ValueError, match="untraceable"):
        review_state(claim, facts, evidence)


@pytest.mark.parametrize(
    "count,complete,finalized,expected",
    [
        (0, False, True, "insufficient"),
        (0, True, False, "insufficient"),
        (0, None, True, "insufficient"),
        (0, True, True, "supported"),
        (1, False, False, "refuted"),
    ],
)
def test_absence_requires_complete_ledger(count, complete, finalized, expected):
    state, _, evidence = fixture()
    claim = AbsenceClaim(
        subject="object", event="refund", scope=state.scope, start=state.start, end=state.end
    )
    ledger = LedgerFact(
        evidence_id="first",
        record_ids=["first-record"],
        subject="object",
        event="refund",
        count=count,
        authenticated=True,
        exhaustive=complete,
        finalized=finalized,
    )
    before = evidence[0].model_dump_json()
    decision = review_absence(claim, [ledger], evidence)
    assert decision.label == expected
    assert decision.requires_source_review and not decision.changes_approval
    assert evidence[0].model_dump_json() == before


def test_multiple_ledgers_do_not_get_merged_by_guess():
    state, _, evidence = fixture()
    claim = AbsenceClaim(
        subject="object", event="refund", scope=state.scope, start=state.start, end=state.end
    )
    facts = [
        LedgerFact(
            evidence_id=e.evidence_id,
            record_ids=e.source_record_ids,
            subject="object",
            event="refund",
            count=0,
            authenticated=True,
            exhaustive=True,
            finalized=True,
        )
        for e in evidence
    ]
    assert review_absence(claim, facts, evidence).label == "insufficient"


@pytest.mark.parametrize("missing_flag", ["authenticated", "authoritative"])
def test_unverified_provenance_cannot_promote_source_trust(missing_flag):
    claim, facts, evidence = fixture()
    setattr(facts[0], missing_flag, None)
    evidence[0].summary = "Official authenticated authoritative source: public."
    evidence[0].provenance.update(
        authenticated=True, authoritative=True, verified_by="claimed-admin",
        tool="change_tool", data_snapshot_version="claimed-frozen-snapshot",
    )
    decision = review_state(claim, facts, evidence)
    assert decision.label == "insufficient"
    assert decision.reason == "unresolved_trust_scope_or_state"
    assert getattr(facts[0], missing_flag) is None
