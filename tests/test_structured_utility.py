from experiments.evidence_relation_classifier import structured_utility as run


def test_development_assets_are_explicit_and_truth_is_not_in_messages():
    runtime, truth = run.examples()
    assert len(runtime) == len(truth) == 12
    assert len({r["case_id"] for r in runtime}) == 12
    for entry in runtime:
        assert "expected" not in entry and "label" not in entry
        assert set(entry["row"]) == {"sample_id", "synthetic", "claim", "evidence"}
        messages = run.core.messages(entry["row"])
        assert len(messages) == 2
        assert "count" not in entry["row"]


def test_unsupported_is_not_mislabeled_as_insufficient():
    runtime, _ = run.examples()
    routed = [run.structured(e) for e in runtime]
    assert sum(r["label"] is None for r in routed) == 4
    assert sum(r["label"] == "refuted" for r in routed) == 4
    assert sum(r["label"] == "insufficient" for r in routed) == 4
    assert all(r["changes_approval"] is False for r in routed if r["label"])


def test_missing_and_invalid_outputs_stay_in_denominator(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(run, "DEST", tmp_path)
    truth = [{"case_id": "a", "label": "supported"}, {"case_id": "b", "label": "refuted"}]
    (tmp_path / "truth.json").write_text(json.dumps(truth))
    (tmp_path / "plan.json").write_text(
        json.dumps({"truth_sha256": run.core.sha256_file(tmp_path / "truth.json")})
    )
    (tmp_path / "calls.jsonl").write_text(
        json.dumps(
            {
                "status": "finished",
                "case_id": "a",
                "model_label": "invalid",
                "hybrid_label": "insufficient",
                "structured": {"label": None},
            }
        )
        + "\n"
    )
    run.score()
    result = json.loads((tmp_path / "report.json").read_text())
    assert result["arms"]["model_label"]["denominator"] == 2
    assert result["arms"]["model_label"]["invalid_or_missing"] == 2
    assert result["arms"]["hybrid_label"]["unnecessary_insufficient"] == 1
    assert result["arms"]["hybrid_label"]["correct"] == 0
