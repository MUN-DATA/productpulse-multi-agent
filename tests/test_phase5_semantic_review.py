import json
from pathlib import Path

import pytest

from app.evaluation.semantic_review import build_unblinded_semantic_report


def test_unblind_rejects_incomplete_review_coverage(tmp_path: Path) -> None:
    packet = {
        "suite_id": "suite",
        "items": [{"review_id": "blind-a", "case_id": "case", "report": {}, "rubric": []}],
    }
    mapping = []
    ledger = {
        "schema_version": "0.1",
        "suite_id": "suite",
        "reviewer": "human",
        "review_method": "blind",
        "reviewed_ids": ["blind-b"],
    }
    packet_path = tmp_path / "packet.json"
    mapping_path = tmp_path / "mapping.json"
    ledger_path = tmp_path / "ledger.json"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")
    mapping_path.write_text(json.dumps(mapping), encoding="utf-8")
    ledger_path.write_text(json.dumps(ledger), encoding="utf-8")

    with pytest.raises(ValueError, match="coverage mismatch"):
        build_unblinded_semantic_report(
            packet_path=packet_path,
            mapping_path=mapping_path,
            ledger_path=ledger_path,
        )
