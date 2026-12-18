"""Read-only optional probe: python -m scripts.review_event_absence claim.json result.json."""

import argparse
import json
from pathlib import Path

from app.analytics.structured_review import AbsenceClaim
from app.config import Settings
from app.repositories.event_absence import EventAbsenceRepository
from app.tools.event_absence import EventAbsenceTool


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("claim", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    claim = AbsenceClaim.model_validate_json(args.claim.read_text())
    # Exclusive creation preserves the first success or failure; never overwrites a run.
    with args.output.open("x") as output:
        record = {"claim": claim.model_dump(mode="json"), "model_calls": 0}
        try:
            result = EventAbsenceTool(EventAbsenceRepository(Settings.from_env())).review(
                claim.subject, claim
            )
            record.update(status="completed", result=result.model_dump(mode="json"))
        except Exception as exc:
            # Connection exceptions may contain connection strings; store type only.
            record.update(status="failed", error_type=type(exc).__name__)
            output.write(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
            raise SystemExit(f"Probe failed ({type(exc).__name__}); see output record.") from None
        output.write(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    print(f"Saved {result.decision.label}: {args.output}")


if __name__ == "__main__":
    main()
