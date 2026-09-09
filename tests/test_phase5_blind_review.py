from __future__ import annotations

import json
from pathlib import Path

from app.evaluation.blind_review import build_blind_review_packet


def test_blind_packet_hides_approach_and_run_identity(tmp_path: Path) -> None:
    source = Path(
        "artifacts/evaluation/phase5-multi-agent-candidate/"
        "20260903T031035113137Z/sol-multi-agent-v0.2-PP-G-001.json"
    )
    packet, mapping = build_blind_review_packet([source], salt="test-salt")
    packet_path = tmp_path / "packet.json"
    packet_path.write_text(packet.model_dump_json(), encoding="utf-8")
    payload = json.loads(packet_path.read_text(encoding="utf-8"))

    assert len(payload["items"]) == 1
    assert "approach" not in payload["items"][0]
    assert "run_id" not in payload["items"][0]
    assert mapping[0].approach == "multi_agent"
    assert mapping[0].run_id


def test_blind_packet_rejects_duplicate_runs() -> None:
    source = Path(
        "artifacts/evaluation/phase5-multi-agent-candidate/"
        "20260903T031035113137Z/sol-multi-agent-v0.2-PP-G-001.json"
    )

    try:
        build_blind_review_packet([source, source], salt="test-salt")
    except ValueError as error:
        assert "duplicate run" in str(error)
    else:
        raise AssertionError("duplicate runs must be rejected")
