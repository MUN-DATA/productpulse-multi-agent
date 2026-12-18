"""Frozen-weight factorial prompt diagnostic on known development data only."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier import v3_balanced_trial as previous

core = previous.core
ROOT = core.base.ROOT / "outputs/v3-prompt-boundary-20261124"
ARMS = ("source", "exclusive", "both")
SOURCE = (
    "Treat the evidence narrative as given, including explicit statements about source "
    "authentication and authority. A response explicitly identified as unauthenticated or "
    "non-authoritative does not override the designated authoritative response. If authority "
    "is unresolved, do not invent a priority."
)
EXCLUSIVE = (
    " When evidence explicitly permits exactly one state or branch for the same entity "
    "and time, an established alternative excludes the claimed alternative. Do not assume "
    "exclusivity when it is not stated."
)


def messages(row, arm):
    result = core.messages(row)
    prompt = result[0]["content"]
    if arm in ("source", "both"):
        prompt = prompt.replace("Treat supplied records as authentic.", SOURCE)
    if arm in ("exclusive", "both"):
        prompt += EXCLUSIVE
    result[0]["content"] = prompt
    return result


def prepare():
    previous.validate()
    previous.verify_exposure()
    ROOT.mkdir(exist_ok=False)
    rows = [
        json.loads(s)
        for s in (previous.ROOT / "runtime.jsonl").read_text().splitlines()
        if json.loads(s)["split"] in ("old_dev", "new_dev")
    ]
    core.RunRecord._write(ROOT / "runtime.json", rows)
    truth = json.loads((previous.ROOT / "truth.json").read_text())
    core.RunRecord._write(ROOT / "truth.json", {s: truth[s] for s in ("old_dev", "new_dev")})
    paths = [
        Path(__file__),
        ROOT / "runtime.json",
        ROOT / "truth.json",
        Path(core.__file__),
        Path(core.base.__file__),
        previous.ROOT / "report.json",
        previous.ROOT / "balanced/calls.jsonl",
    ]
    core.RunRecord._write(
        ROOT / "plan.json",
        {
            "hashes": {str(p): core.sha256_file(p) for p in paths},
            "model": core.asset_hashes(core.base.MODEL),
            "adapter": core.asset_hashes(previous.ROOT / "balanced/adapter"),
            "messages": core.digest_json({a: [messages(r["row"], a) for r in rows] for a in ARMS}),
            "arms": list(ARMS),
            "calls": 99,
            "timeout": 600,
            "selection": "report all arms; no automatic training or promotion",
            "scope": "known development; prompt change only, not new fine-tuning benefit",
        },
    )


def validate():
    p = json.loads((ROOT / "plan.json").read_text())
    for name, h in p["hashes"].items():
        if core.sha256_file(Path(name)) != h:
            raise ValueError("frozen input drift")
    if (
        core.asset_hashes(core.base.MODEL) != p["model"]
        or core.asset_hashes(previous.ROOT / "balanced/adapter") != p["adapter"]
    ):
        raise ValueError("weight drift")


def worker():
    validate()
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tok = load(str(core.base.MODEL), adapter_path=str(previous.ROOT / "balanced/adapter"))
    journal = core.RunRecord(ROOT / "calls.jsonl", {"plan": core.sha256_file(ROOT / "plan.json")})
    rows = json.loads((ROOT / "runtime.json").read_text())
    for arm in ARMS:
        for r in rows:
            identity = dict(arm=arm, split=r["split"], sample_id=r["row"]["sample_id"])
            journal.append({"status": "started", **identity})
            prompt = tok.apply_chat_template(
                messages(r["row"], arm),
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            raw = generate(
                model,
                tok,
                prompt=prompt,
                max_tokens=64,
                sampler=make_sampler(temp=0),
                verbose=False,
            )
            journal.append(
                {"status": "finished", **identity, "raw_output": raw, "label": core.base.parse(raw)}
            )
    journal.complete()


def score():
    validate()
    path = ROOT / "calls.jsonl"
    marker = json.loads(Path(str(path) + ".run/completed.json").read_text())
    if marker != {"predictions": 198, "output_sha256": core.sha256_file(path)}:
        raise ValueError("incomplete run")
    rows = [json.loads(s) for s in path.read_text().splitlines()]
    done = [r for r in rows if r["status"] == "finished"]
    if len({(r["arm"], r["sample_id"]) for r in done}) != 99:
        raise ValueError("identity mismatch")
    truth = json.loads((ROOT / "truth.json").read_text())
    results = {}
    for arm in ARMS:
        results[arm] = {
            s: (previous.prior.relation.metrics if s == "new_dev" else core.classify)(
                t, [r for r in done if r["arm"] == arm and r["split"] == s]
            )
            for s, t in truth.items()
        }
        results[arm]["dev_gate"] = previous.audit.eligible(
            results[arm]["old_dev"], results[arm]["new_dev"]
        )
    core.RunRecord._write(
        ROOT / "report.json",
        {
            "arms": results,
            "calls": 99,
            "training_runs": 0,
            "paid_api_calls": 0,
            "independent_test": False,
        },
    )
    print(
        json.dumps(
            {
                a: {
                    "old": r["old_dev"]["correct"],
                    "new": r["new_dev"]["correct"],
                    "gate": r["dev_gate"],
                }
                for a, r in results.items()
            },
            indent=2,
        )
    )


def run():
    validate()
    with (ROOT / "worker.log").open("x") as log:
        try:
            subprocess.run(
                [sys.executable, "-m", __spec__.name, "worker"],
                check=True,
                timeout=600,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        except Exception as exc:
            core.RunRecord._write(ROOT / "failure.json", {"type": type(exc).__name__})
            raise
    score()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("prepare", "run", "worker", "score"))
    globals()[p.parse_args().action]()
