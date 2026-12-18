"""Freeze task-matched synthetic holdout before inference; never train on it."""

import argparse
import gc
import json
import random
import re
import signal
import time
from difflib import SequenceMatcher
from pathlib import Path

from experiments.evidence_relation_classifier import v3_repeats as repeats
from experiments.evidence_relation_classifier import v3_semantic as core

DATA = core.base.ROOT / "v3_holdout"
OUT = core.base.ROOT / "outputs/v3-heldout-20261123"
SEEDS = (20261120, *repeats.SEEDS)
write = core.RunRecord._write


def normalized(text):
    return " ".join(re.findall(r"[a-z]+", text.lower()))


def prepare():
    # Authoring-only import; inference does not import catalog or load Golden.
    from experiments.evidence_relation_classifier.v3_holdout_catalog import FAMILIES

    core.validate()
    old_rows = [r for _, r in core.assets.runtime_rows()]
    old_text = [normalized(r["claim"]["text"] + " " + r["evidence"]["text"]) for r in old_rows]
    runtime, golden, similarities = [], [], []
    scope = {"platform": "web", "region": "synthetic", "cohort": "target"}
    window = {"start": "2026-02-01T10:00:00Z", "end": "2026-02-01T11:00:00Z"}
    rng = random.Random(20261123)
    for family, (name, claim, evidence, novelty) in enumerate(FAMILIES, 1):
        variants = list(zip(core.base.LABELS, evidence, strict=True))
        rng.shuffle(variants)
        for number, (label, text) in enumerate(variants, 1):
            sid = f"PP-FT3-T-F{family:02d}-P{number}"
            row = {
                "sample_id": sid,
                "synthetic": True,
                "claim": {
                    "text": claim,
                    "feature": "observable_claim",
                    "scope": scope,
                    "window": window,
                },
                "evidence": {"text": text, "scope": scope, "window": window},
            }
            core.messages(row)
            if core.boundary.decide(row)["route"] != "semantic":
                raise ValueError("holdout unexpectedly enters fixture numeric parser")
            if core.assets.rule(row) != "abstain":
                raise ValueError("recheck documented rules coverage")
            joined = normalized(claim + " " + text)
            similarity, nearest = max(
                (SequenceMatcher(None, joined, old).ratio(), i) for i, old in enumerate(old_text)
            )
            if joined in old_text or similarity >= 0.85:
                raise ValueError("exact or near duplicate requires review before freezing")
            similarities.append(
                {
                    "sample_id": sid,
                    "nearest_id": old_rows[nearest]["sample_id"],
                    "ratio": similarity,
                }
            )
            runtime.append(row)
            golden.append(
                {
                    "sample_id": sid,
                    "family": name,
                    "label": label,
                    "novelty_review": novelty,
                    "review": "Codex authored, nonblind",
                }
            )
    assert len(runtime) == 36 and len({r["sample_id"] for r in runtime}) == 36
    assert not {r["sample_id"] for r in runtime} & {r["sample_id"] for r in old_rows}
    assert len({normalized(r["claim"]["text"] + r["evidence"]["text"]) for r in runtime}) == 36
    rng.shuffle(runtime)
    DATA.mkdir(exist_ok=False)
    for name, rows in (("runtime", runtime), ("golden", golden)):
        with (DATA / f"{name}.jsonl").open("x") as handle:
            handle.write("".join(json.dumps(r) + "\n" for r in rows))
    write(DATA / "dedup.json", {"pairs": similarities, "semantic_independence_proven": False})
    paths = [
        Path(__file__),
        Path(__file__).with_name("v3_holdout_catalog.py"),
        DATA / "runtime.jsonl",
        DATA / "golden.jsonl",
        DATA / "dedup.json",
    ]
    source = json.loads((core.ROOT / "plan.json").read_text())
    write(
        DATA / "manifest.json",
        {
            "hashes": {**source["hashes"], **{str(p): core.sha256_file(p) for p in paths}},
            "environment": source["environment"],
            "model": source["model"],
            "prompt": core.PROMPT,
            "demos": source["demos"],
            "pairs": 36,
            "families": 12,
            "arms": ["few", *[str(s) for s in SEEDS]],
            "max_model_calls": 144,
            "timeout_seconds": 900,
            "max_output_tokens": 64,
            "temperature": 0,
            "nominated_seed": 20261120,
            "gate": "Every seed: Macro-F1>=0.80, class recalls>=0.75, valid=36, F1>=few",
            "review": "Codex-authored nonblind synthetic holdout, no independent human reviewer",
            "limitations": "Unseen records with related skills; semantic independence not proven",
            "on_failure": "Retain every output, no tuning or rerun represented as held-out success",
        },
    )


def preflight():
    manifest = json.loads((DATA / "manifest.json").read_text())
    for path, digest in manifest["hashes"].items():
        if core.sha256_file(Path(path)) != digest:
            raise ValueError("holdout/configuration drift")
    if core.environment() != manifest["environment"]:
        raise ValueError("environment drift")
    if core.asset_hashes(core.base.MODEL) != manifest["model"]:
        raise ValueError("base model drift")
    stability = json.loads((repeats.ROOT / "report.json").read_text())
    if not stability["stability_gate"]:
        raise ValueError("three-seed gate failed; no held-out inference allowed")
    directories = {20261120: repeats.SOURCE, **{s: repeats.ROOT / str(s) for s in repeats.SEEDS}}
    adapters = {}
    for seed, directory in directories.items():
        completion = json.loads((directory / "lora.jsonl.run/completed.json").read_text())
        if completion != {
            "predictions": 132,
            "output_sha256": core.sha256_file(directory / "lora.jsonl"),
        }:
            raise ValueError("incomplete seed predictions")
        report = json.loads((directory / "report.json").read_text())
        if not report["candidate_gate"]:
            raise ValueError("seed gate failed")
        adapter = directory / "adapter"
        adapters[str(seed)] = {
            "path": str(adapter),
            "sha256": core.sha256_file(adapter / "adapters.safetensors"),
        }
        if seed != 20261120 and adapters[str(seed)]["sha256"] != report["adapter_sha256"]:
            raise ValueError("adapter changed after development scoring")
    if adapters["20261120"]["sha256"] != (
        "d63104cdea53a9f15a62f80f92135a035c507bc26c4ea9ad556a6033e7cd0b8a"
    ):
        raise ValueError("first nominated adapter drift")
    rows = [json.loads(line) for line in (DATA / "runtime.jsonl").read_text().splitlines()]
    if len(rows) != 36 or len({r["sample_id"] for r in rows}) != 36:
        raise ValueError("runtime identity mismatch")
    for row in rows:
        core.messages(row)
    return manifest, adapters, rows


def run():
    manifest, adapters, rows = preflight()  # Before importing GPU/model client.
    OUT.mkdir(exist_ok=False)
    journal = core.RunRecord(
        OUT / "calls.jsonl",
        {
            "manifest": core.sha256_file(DATA / "manifest.json"),
            "adapters": adapters,
        },
    )
    signal.alarm(manifest["timeout_seconds"])
    import mlx.core as mx
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    for arm in manifest["arms"]:
        model, tokenizer = load(
            str(core.base.MODEL), adapter_path=None if arm == "few" else adapters[arm]["path"]
        )
        for row in rows:
            journal.append({"status": "started", "arm": arm, "sample_id": row["sample_id"]})
            prompt = tokenizer.apply_chat_template(
                core.messages(row, manifest["demos"] if arm == "few" else ()),
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            started = time.monotonic()
            raw = generate(
                model,
                tokenizer,
                prompt=prompt,
                max_tokens=64,
                sampler=make_sampler(temp=0),
                verbose=False,
            )
            journal.append(
                {
                    "status": "finished",
                    "arm": arm,
                    "sample_id": row["sample_id"],
                    "label": core.base.parse(raw),
                    "raw_output": raw,
                    "input_tokens": len(tokenizer.encode(prompt)),
                    "output_tokens_reencoded": len(tokenizer.encode(raw)),
                    "latency_ms": (time.monotonic() - started) * 1000,
                }
            )
        model = tokenizer = None
        gc.collect()
        mx.clear_cache()
    journal.complete()
    signal.alarm(0)
    score()


def score():
    manifest = json.loads((DATA / "manifest.json").read_text())
    for path, digest in manifest["hashes"].items():
        if core.sha256_file(Path(path)) != digest:
            raise ValueError("frozen evaluation asset drift")
    calls = [json.loads(s) for s in (OUT / "calls.jsonl").read_text().splitlines()]
    marker = json.loads((OUT / "calls.jsonl.run/completed.json").read_text())
    if marker != {"predictions": 288, "output_sha256": core.sha256_file(OUT / "calls.jsonl")}:
        raise ValueError("incomplete heldout")
    starts = [(c["arm"], c["sample_id"]) for c in calls if c["status"] == "started"]
    finished = [c for c in calls if c["status"] == "finished"]
    if starts != [(c["arm"], c["sample_id"]) for c in finished] or len(set(starts)) != 144:
        raise ValueError("duplicate or mismatched calls")
    # First Golden read in evaluation, after all model outputs have been persisted.
    golden = [json.loads(s) for s in (DATA / "golden.jsonl").read_text().splitlines()]
    manifest = json.loads((DATA / "manifest.json").read_text())
    reports = {
        arm: core.classify(golden, [c for c in finished if c["arm"] == arm])
        for arm in manifest["arms"]
    }
    gate = all(
        r["valid"] == 36
        and r["macro_f1"] >= 0.80
        and r["macro_f1"] >= reports["few"]["macro_f1"]
        and all(v["recall"] >= 0.75 for v in r["per_class"].values())
        for arm, r in reports.items()
        if arm != "few"
    )
    write(
        OUT / "report.json",
        {
            "arms": reports,
            "holdout_gate": gate,
            "model_calls": 144,
            "pairs": 36,
            "families": 12,
            "rules_coverage": 0,
            "rules_note": "Existing numeric/metadata rules abstain on all semantic-only cases",
            "paid_api_calls": 0,
            "review": manifest["review"],
            "failures": [
                c
                for c in finished
                if c["label"]
                != next(r["label"] for r in golden if r["sample_id"] == c["sample_id"])
            ],
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run", "score"))
    args = parser.parse_args()
    {"prepare": prepare, "run": run, "score": score}[args.action]()
