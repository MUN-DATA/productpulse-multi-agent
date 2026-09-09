from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.evaluation.suite import load_phase5_suite

DEFAULT_MANIFEST = Path("evaluation/suites/phase5-v0.1.json")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate Phase 5 suite boundaries without model or database calls."
    )
    parser.add_argument("manifest", nargs="?", type=Path, default=DEFAULT_MANIFEST)
    return parser.parse_args()


def main() -> int:
    manifest = load_phase5_suite(parse_args().manifest)
    print(json.dumps(manifest.summary(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
