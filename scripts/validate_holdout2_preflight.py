from __future__ import annotations

import argparse
from pathlib import Path

from app.config import Settings
from app.evaluation.holdout2 import load_holdout2_manifest
from app.evaluation.holdout2_preflight import (
    assert_holdout2_database_ready,
    build_holdout2_preflight,
)

MANIFEST = Path("evaluation/suites/holdout-v0.2.json")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate frozen PP-H2 without an API call.")
    parser.add_argument("--database", action="store_true")
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    manifest = load_holdout2_manifest(MANIFEST)
    report = build_holdout2_preflight(manifest)
    if args.database:
        assert_holdout2_database_ready(Settings.from_env(), manifest)
    payload = report.model_dump_json(indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
