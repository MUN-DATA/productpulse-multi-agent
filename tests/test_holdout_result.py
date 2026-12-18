import json
from pathlib import Path

from app.evaluation.holdout import load_holdout_suite
from app.evaluation.semantic_review import build_unblinded_semantic_report

SUITE = Path("evaluation/suites/holdout-v0.1.json")
PACKET = Path("evaluation/manual/holdout-v0.1/review-packet.json")
MAPPING = Path("evaluation/manual/holdout-v0.1/review-mapping.json")
LEDGER = Path("evaluation/manual/holdout-v0.1/review-ledger.json")
RESULT = Path("evaluation/results/holdout-v0.1.json")


def test_holdout_result_is_reproducible_from_all_48_preserved_records() -> None:
    suite = load_holdout_suite(SUITE)
    stored = json.loads(RESULT.read_text(encoding="utf-8"))
    rebuilt = build_unblinded_semantic_report(
        packet_path=PACKET,
        mapping_path=MAPPING,
        ledger_path=LEDGER,
    )

    assert rebuilt == stored
    assert stored["review_item_count"] == suite.paid_run_count == 48
    assert stored["review_method"].startswith("Unblinded rubric review")
    assert stored["aggregates"]["single_agent"]["deterministic_pass_count"] == 4
    assert stored["aggregates"]["no_reviewer"]["deterministic_pass_count"] == 23
    assert sum(
        approach["estimated_cost_usd"] for approach in stored["aggregates"].values()
    ) == 1.708784
