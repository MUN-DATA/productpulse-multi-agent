"""New minimal relation development controls; no tuning, training or heldout claims."""
# ruff: noqa: E501

import argparse
import gc
import json
import subprocess
import sys
from pathlib import Path

from experiments.evidence_relation_classifier import v3_balanced_trial as prior

core = prior.core
ROOT = core.base.ROOT / "outputs/v3-binding-probe-20261126"
ARMS = ("base", "lora")


def cases():
    families = [
        (
            "exclusive_assignment",
            "Parcel N was assigned to the inspection lane.",
            [
                (
                    "Each parcel is assigned to exactly one lane.",
                    "Parcel N was assigned to the inspection lane; parcel M to the express lane.",
                ),
                (
                    "Each parcel is assigned to exactly one lane.",
                    "Parcel M was assigned to the inspection lane; parcel N to the express lane.",
                ),
                (
                    "Each parcel is assigned to exactly one lane.",
                    "Parcel M was assigned to the express lane; the assignment for parcel N is missing.",
                ),
            ],
        ),
        (
            "authoritative_source",
            "The effective settlement currency of account V is EUR.",
            [
                (
                    "The settlement registry governs current currency; the copied spreadsheet has no authority.",
                    "The registry lists account V as EUR; the spreadsheet lists account V as USD.",
                ),
                (
                    "The copied spreadsheet governs current currency; the settlement registry has no authority.",
                    "The registry lists account V as EUR; the spreadsheet lists account V as USD.",
                ),
                (
                    "Which source governs current currency is unresolved; neither source supersedes the other.",
                    "The registry lists account V as EUR; the spreadsheet lists account V as USD.",
                ),
            ],
        ),
        (
            "exception_membership",
            "Shipment H is exempt from the handling fee.",
            [
                (
                    "Only shipments in the relief program are exempt from the handling fee.",
                    "Shipment H is enrolled in the relief program; shipment J is not enrolled.",
                ),
                (
                    "Only shipments in the relief program are exempt from the handling fee.",
                    "Shipment J is enrolled in the relief program; shipment H is not enrolled.",
                ),
                (
                    "Only shipments in the relief program are exempt from the handling fee.",
                    "Shipment J is enrolled; whether shipment H is enrolled is unknown.",
                ),
            ],
        ),
    ]
    # Explicit sufficiency as well as necessity; avoid interpreting "only" as iff.
    families[2][2][:] = [(a + " Every enrolled shipment is exempt.", b) for a, b in families[2][2]]
    scope = dict(platform="web", region="synthetic", cohort="binding-dev")
    window = dict(start="2026-11-20T00:00:00Z", end="2026-11-21T00:00:00Z")
    runtime, truth = [], []
    for f, (family, claim, triples) in enumerate(families, 1):
        for p, ((a, b), label) in enumerate(zip(triples, core.base.LABELS), 1):
            for order in ("forward", "reverse"):
                sample_id = f"PP-BD-F{f:02}-P{p}-{order}"
                row = dict(
                    sample_id=sample_id,
                    synthetic=True,
                    claim=dict(text=claim, feature="observable_claim", scope=scope, window=window),
                    evidence=dict(
                        text=" ".join((a, b) if order == "forward" else (b, a)),
                        scope=scope,
                        window=window,
                    ),
                )
                runtime.append(row)
                truth.append(
                    dict(
                        sample_id=sample_id,
                        label=label,
                        family=family,
                        pair_key=f"{family}:{p}",
                        order=order,
                    )
                )
    return runtime, truth


def prepare():
    prior.validate()
    runtime, truth = cases()
    ROOT.mkdir(exist_ok=False)
    core.RunRecord._write(ROOT / "runtime.json", runtime)
    core.RunRecord._write(ROOT / "truth.json", truth)
    core.RunRecord._write(
        ROOT / "plan.json",
        {
            "hashes": {
                str(p): core.sha256_file(p)
                for p in (
                    Path(__file__),
                    Path(core.__file__),
                    Path(core.base.__file__),
                    ROOT / "runtime.json",
                    ROOT / "truth.json",
                )
            },
            "model": core.asset_hashes(core.base.MODEL),
            "adapter": core.asset_hashes(prior.ROOT / "balanced/adapter"),
            "messages": core.digest_json([core.messages(r) for r in runtime]),
            "calls": 36,
            "timeout": 600,
            "arms": list(ARMS),
            "scope": "failure-informed same-author development; no independent blind review",
            "decision": "report all families; no automatic training or promotion",
        },
    )


def validate():
    plan = json.loads((ROOT / "plan.json").read_text())
    for name, h in plan["hashes"].items():
        if core.sha256_file(Path(name)) != h:
            raise ValueError("asset drift")
    if (
        core.asset_hashes(core.base.MODEL) != plan["model"]
        or core.asset_hashes(prior.ROOT / "balanced/adapter") != plan["adapter"]
    ):
        raise ValueError("weight drift")


def worker():
    validate()
    import mlx.core as mx
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    rows = json.loads((ROOT / "runtime.json").read_text())
    journal = core.RunRecord(ROOT / "calls.jsonl", {"plan": core.sha256_file(ROOT / "plan.json")})
    for arm in ARMS:
        model, tok = load(
            str(core.base.MODEL),
            adapter_path=(str(prior.ROOT / "balanced/adapter") if arm == "lora" else None),
        )
        for row in rows:
            identity = dict(arm=arm, sample_id=row["sample_id"])
            journal.append({"status": "started", **identity})
            prompt = tok.apply_chat_template(
                core.messages(row),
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
        model = tok = None
        gc.collect()
        mx.clear_cache()
    journal.complete()


def score():
    validate()
    path = ROOT / "calls.jsonl"
    marker = json.loads(Path(str(path) + ".run/completed.json").read_text())
    if marker != {"predictions": 72, "output_sha256": core.sha256_file(path)}:
        raise ValueError("incomplete run")
    logs = [json.loads(s) for s in path.read_text().splitlines()]
    done = [r for r in logs if r["status"] == "finished"]
    truth = json.loads((ROOT / "truth.json").read_text())
    expected = {(a, t["sample_id"]) for a in ARMS for t in truth}
    if len(done) != 36 or {(r["arm"], r["sample_id"]) for r in done} != expected:
        raise ValueError("wrong predictions")
    results = {
        a: prior.prior.relation.metrics(truth, [r for r in done if r["arm"] == a]) for a in ARMS
    }
    family = {
        a: {
            f: core.classify(
                [t for t in truth if t["family"] == f],
                [
                    r
                    for r in done
                    if r["arm"] == a
                    and r["sample_id"] in {t["sample_id"] for t in truth if t["family"] == f}
                ],
            )
            for f in sorted({t["family"] for t in truth})
        }
        for a in ARMS
    }
    core.RunRecord._write(
        ROOT / "report.json",
        dict(results=results, by_family=family, calls=36, training_runs=0, independent_test=False),
    )
    print(
        json.dumps(
            {
                a: {
                    "correct": r["correct"],
                    "relation": r["relation_both_correct"],
                    "order": r["order_both_correct"],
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
    p.add_argument("action", choices=("prepare", "worker", "run", "score"))
    globals()[p.parse_args().action]()
