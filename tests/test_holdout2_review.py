from pathlib import Path

from app.evaluation.holdout2_review import build_holdout2_review_packet

MOCK_RECORDS = Path("artifacts/evaluation/holdout-v0.2/mock-preflight.jsonl")


def test_holdout2_review_packet_hides_approach_identity(tmp_path: Path) -> None:
    all_records = MOCK_RECORDS.read_text(encoding="utf-8").splitlines()
    records = [all_records[0], all_records[36]]
    paths = []
    for index, payload in enumerate(records):
        path = tmp_path / f"record-{index}.json"
        path.write_text(payload, encoding="utf-8")
        paths.append(path)

    packet, mapping = build_holdout2_review_packet(paths, salt="test-only")

    assert len(packet.items) == len(mapping) == 2
    assert packet.approach_identity_hidden is True
    assert all("approach" not in item.model_dump() for item in packet.items)
    assert {item.approach for item in mapping} == {"single_agent", "no_reviewer"}
