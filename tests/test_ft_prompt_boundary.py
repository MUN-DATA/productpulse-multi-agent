from experiments.evidence_relation_classifier import v3_prompt_boundary as trial


def test_factorial_changes_system_only_and_no_answer_leakage():
    row = trial.previous.prior.rows()[0]["row"]
    original = trial.core.messages(row)
    for arm in trial.ARMS:
        result = trial.messages(row, arm)
        assert result[1:] == original[1:]
        assert len(result) == 2
        assert ("Treat supplied records as authentic." not in result[0]["content"]) == (
            arm in ("source", "both")
        )
        assert (trial.EXCLUSIVE in result[0]["content"]) == (arm in ("exclusive", "both"))
    assert trial.messages(row, "both")[0]["content"] == (
        trial.messages(row, "source")[0]["content"] + trial.EXCLUSIVE
    )
