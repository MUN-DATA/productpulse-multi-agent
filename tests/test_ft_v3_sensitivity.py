import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_relation_classifier import v3_sensitivity as probe  # noqa: E402


def test_controls_change_evidence_only_and_do_not_expose_labels():
    rows = probe.probes()
    assert len(rows) == len({p["row"]["sample_id"] for p in rows}) == 12
    for family in probe.CASES:
        selected = [p for p in rows if p["family"] == family]
        assert len({str(p["row"]["claim"]) for p in selected}) == 1
        assert {p["expected"] for p in selected} == {"supported", "refuted", "insufficient"}
        for p in selected:
            message = probe.core.messages(p["row"])[-1]["content"]
            assert p["row"]["sample_id"] not in message
            assert '"expected"' not in message
    authority = {p["variant"]: p for p in rows if p["family"] == "authority"}
    assert authority["stale_distractor"]["row"]["evidence"]["text"].startswith(
        authority["clean"]["row"]["evidence"]["text"]
    )
