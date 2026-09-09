from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.evaluation.semantic_review import build_unblinded_semantic_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate, unblind, and aggregate Phase 5 review.")
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--mapping", required=True, type=Path)
    parser.add_argument("--ledger", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = build_unblinded_semantic_report(
        packet_path=args.packet,
        mapping_path=args.mapping,
        ledger_path=args.ledger,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "review_items": report["review_item_count"],
        "aggregates": report["aggregates"],
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
