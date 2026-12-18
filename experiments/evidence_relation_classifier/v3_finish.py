"""Bounded supervisor for an already-running repetition batch; no training retries."""

import json
import subprocess
import sys
import time
from pathlib import Path

from experiments.evidence_relation_classifier import v3_holdout as holdout
from experiments.evidence_relation_classifier import v3_repeats as repeats


def readiness():
    batch = repeats.ROOT / "batch.jsonl"
    if not batch.exists():
        return "waiting"
    lines = batch.read_text().splitlines()
    # A writer may be between write and newline. Retry instead of treating partial JSON as success.
    try:
        events = [json.loads(line) for line in lines]
    except json.JSONDecodeError:
        return "waiting"
    if any(e.get("status") == "failed" for e in events):
        return "engineering_failed"
    complete = Path(str(batch) + ".run/completed.json")
    if not complete.exists():
        return "waiting"
    marker = json.loads(complete.read_text())
    if marker != {"predictions": 4, "output_sha256": repeats.core.sha256_file(batch)}:
        raise ValueError("repetition completion mismatch")
    report = json.loads((repeats.ROOT / "report.json").read_text())
    return "ready" if report["stability_gate"] else "quality_failed"


def main():
    journal = repeats.core.RunRecord(
        repeats.ROOT / "followup.jsonl",
        {
            "code": repeats.core.sha256_file(Path(__file__)),
            "holdout_manifest": repeats.core.sha256_file(holdout.DATA / "manifest.json"),
            "max_wait_seconds": 5400,
            "heldout_timeout_seconds": 960,
            "training_retries": 0,
            "paid_api_calls": 0,
        },
    )
    journal.append({"stage": "wait_for_repeats", "status": "started"})
    deadline = time.monotonic() + 5400
    while time.monotonic() < deadline:
        state = readiness()
        if state != "waiting":
            break
        time.sleep(15)
    else:
        state = "wait_timeout"
    journal.append({"stage": "repeat_gate", "status": state})
    if state != "ready":
        repeats.write(
            repeats.ROOT / "followup_report.json",
            {
                "status": state,
                "heldout_executed": False,
                "automatic_retry": False,
            },
        )
        journal.complete()
        return
    journal.append({"stage": "heldout", "status": "started"})
    try:
        with (repeats.ROOT / "heldout.log").open("x") as log:
            subprocess.run(
                [sys.executable, "-m", holdout.__name__, "run"],
                check=True,
                timeout=960,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        result = json.loads((holdout.OUT / "report.json").read_text())
        repeats.write(
            repeats.ROOT / "followup_report.json",
            {
                "status": "completed",
                "heldout_executed": True,
                "holdout_gate": result["holdout_gate"],
                "heldout_report_sha256": repeats.core.sha256_file(holdout.OUT / "report.json"),
                "integration_executed": False,
                "paid_api_calls": 0,
            },
        )
        journal.append({"stage": "heldout", "status": "finished"})
        journal.complete()
    except Exception as error:
        journal.append({"stage": "heldout", "status": "failed", "error": repr(error)})
        raise


if __name__ == "__main__":
    main()
