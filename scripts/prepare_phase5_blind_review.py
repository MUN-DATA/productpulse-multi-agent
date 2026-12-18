from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.evaluation.blind_review import build_blind_review_packet


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create an approach-blinded semantic review packet from formal records."
    )
    parser.add_argument("records", nargs="+", type=Path)
    parser.add_argument("--salt", required=True)
    parser.add_argument("--suite-id", default="productpulse-phase5-core")
    parser.add_argument("--output-dir", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    packet, mapping = build_blind_review_packet(
        args.records,
        salt=args.salt,
        suite_id=args.suite_id,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "review-packet.json").write_text(
        packet.model_dump_json(indent=2), encoding="utf-8"
    )
    (args.output_dir / "review-mapping.json").write_text(
        json.dumps(
            [item.model_dump(mode="json") for item in mapping],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps({"review_items": len(packet.items)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
