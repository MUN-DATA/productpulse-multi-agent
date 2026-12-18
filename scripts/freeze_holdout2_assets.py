from __future__ import annotations

import argparse
import platform
from pathlib import Path

from app.evaluation.holdout2 import FrozenAssetDigests, environment_versions, sha256_file

LOCK_PATH = Path("evaluation/suites/holdout-v0.2.lock.json")
FROZEN_FILES = (
    "evaluation/suites/holdout-v0.2.json",
    "sql/seeds/holdout2_001_036.sql",
    "sql/migrations/016_holdout2_truth.sql",
    "sql/validation/validate_holdout2.sql",
    "app/models/diagnosis.py",
    "app/models/evidence.py",
    "app/models/investigation.py",
    "app/baseline/prompts.py",
    "app/baseline/runner.py",
    "app/baseline/retry.py",
    "app/baseline/structured_model.py",
    "app/baseline/openai_client.py",
    "app/multi_agent/coordinator.py",
    "app/multi_agent/no_reviewer.py",
    "app/multi_agent/runtime.py",
    "app/multi_agent/approval_policy.py",
    "app/evidence_roles.py",
    "app/repositories/behavior.py",
    "app/repositories/feedback.py",
    "app/repositories/change.py",
    "app/tools/behavior.py",
    "app/tools/feedback.py",
    "app/tools/change.py",
    "app/evaluation/holdout2.py",
    "app/evaluation/holdout2_catalog.py",
    "app/evaluation/holdout2_preflight.py",
    "app/evaluation/holdout2_scoring.py",
    "app/evaluation/holdout2_review.py",
    "scripts/run_holdout2_batch.py",
    "scripts/prepare_holdout2_review.py",
    "scripts/build_holdout2_assets.py",
    "scripts/validate_holdout2_preflight.py",
)


def frozen_files() -> tuple[str, ...]:
    # Include transitive local execution dependencies, not only the entry point.
    return tuple(
        sorted(
            set(FROZEN_FILES)
            | {
                str(path)
                for directory in ("app", "scripts")
                for path in Path(directory).rglob("*.py")
            }
            | {"pyproject.toml"}
        )
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Freeze PP-H2 evaluation asset hashes.")
    parser.add_argument("--write", action="store_true")
    return parser.parse_args()


def main() -> int:
    lock = FrozenAssetDigests(
        schema_version="0.2",
        suite_id="productpulse-independent-holdout-pp-h2",
        files_sha256={path: sha256_file(Path(path)) for path in frozen_files()},
        python_version=platform.python_version(),
        package_versions=environment_versions(),
    )
    if not parse_args().write:
        print(lock.model_dump_json(indent=2))
        raise SystemExit("Dry run only: use --write to freeze PP-H2 asset hashes")
    LOCK_PATH.write_text(lock.model_dump_json(indent=2), encoding="utf-8")
    print(f"froze {len(lock.files_sha256)} PP-H2 assets")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
