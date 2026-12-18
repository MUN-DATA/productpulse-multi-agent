from copy import deepcopy

from experiments.evidence_relation_classifier import v3_checkpoint_audit as audit


def test_candidate_requires_both_old_and_new_capabilities():
    old = dict(correct=21, valid=21)
    new = dict(
        valid=12,
        correct=11,
        relation_both_correct=3,
        order_both_correct=5,
        per_class={"insufficient": {"recall": 1}},
    )
    assert audit.eligible(old, new)
    assert not audit.eligible({**old, "correct": 20}, new)
    assert not audit.eligible(old, {**new, "relation_both_correct": 2})
    assert not audit.eligible(old, {**new, "correct": 10})
    changed = deepcopy(new)
    changed["per_class"]["insufficient"]["recall"] = 0.75
    assert not audit.eligible(old, changed)


def test_trajectory_contains_only_development_not_original_test():
    rows = [r for r in audit.trial.rows() if r["split"] in ("old_dev", "new_dev")]
    assert len(rows) == 33
    assert len({r["row"]["sample_id"] for r in rows}) == 33
    assert len(audit.STEPS) * len(rows) == 198
    assert all("label" not in r["row"] for r in rows)
