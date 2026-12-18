"""Sequential local training and development scoring, with durable process status."""

import json
import os
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier.productpulse_ft.run_record import RunRecord
from experiments.evidence_relation_classifier.productpulse_ft.schema import sha256_file
from experiments.evidence_relation_classifier.train_field_ablation import DEST, ROOT, validate_plan


def main():
    plan = json.loads((DEST / "plan.json").read_text())
    validate_plan(plan)
    record = RunRecord(DEST / "batch.jsonl", {
        "pid": os.getpid(), "plan_sha256": sha256_file(DEST / "plan.json"),
        "orchestrator_sha256": sha256_file(Path(__file__)),
        "scorer_sha256": sha256_file(ROOT / "score_train_field_ablation.py"),
        "assessment_sources": {str(p): sha256_file(p) for p in
                               [ROOT / "data/dev.jsonl", ROOT / "data_v2/hard_dev.jsonl"]},
        "scope": "two training arms, final checkpoint development scoring only",
    })
    commands = []
    for arm in ("keep", "remove"):
        commands.append((f"train-{arm}", [sys.executable, "-u", "-m",
                         "experiments.evidence_relation_classifier.train_field_ablation",
                         "run", "--profile", arm], 3700))
    for arm in ("keep", "remove"):
        for split in ("dev", "hard_dev"):
            commands.append((f"predict-{arm}-{split}", [sys.executable, "-m",
                "experiments.evidence_relation_classifier.productpulse_ft.predict_mlx",
                "--model", plan["model"], "--adapter", str(DEST / f"adapter-{arm}"),
                "--split", split, "--limitations-profile", "remove",
                "--output", str(DEST / f"predict-{arm}-{split}.jsonl")], 1800))
    commands.append(("score", [sys.executable, "-m",
                     "experiments.evidence_relation_classifier.score_train_field_ablation",
                     "--output", str(DEST / "paired-report.json")], 120))
    for name, command, timeout in commands:
        record.append({"stage": name, "status": "started", "command": command})
        try:
            with (DEST / f"log-{name}.txt").open("x") as log:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                                        timeout=timeout, check=False)
            record.append({"stage": name, "status": "finished", "returncode": result.returncode})
            if result.returncode:
                return result.returncode
        except Exception as error:
            record.append({"stage": name, "status": "failed", "error": repr(error)})
            raise
    record.complete()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
