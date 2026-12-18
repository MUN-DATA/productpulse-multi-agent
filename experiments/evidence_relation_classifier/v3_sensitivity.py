"""Post-test developmental counterfactuals, not a new held-out benchmark."""
# ruff: noqa: E501

import argparse
import gc
import json
import signal
from pathlib import Path

from experiments.evidence_relation_classifier import v3_semantic as core

DEST = core.base.ROOT / "outputs/v3-sensitivity-20261123"
# Variant, evidence, expected label. Expected labels never enter messages.
CASES = {
    "commit": (
        "Execution E committed the requested customer-address change.",
        [
            (
                "negative",
                "The final execution journal states that E did not commit the customer-address change.",
                "refuted",
            ),
            (
                "positive",
                "The final execution journal states that E committed the customer-address change.",
                "supported",
            ),
            (
                "dry_run",
                "The final execution journal states that E performed a dry run without writing the customer-address change.",
                "refuted",
            ),
            (
                "unknown",
                "The execution journal is unavailable; whether E committed the customer-address change is unknown.",
                "insufficient",
            ),
        ],
    ),
    "precedence": (
        "Tenant T's effective export permission is enabled.",
        [
            (
                "tenant_first",
                "The tenant override takes precedence over the organization default. T's override is disabled. The organization default is enabled.",
                "refuted",
            ),
            (
                "organization_first",
                "The organization default takes precedence over the tenant override. T's override is disabled. The organization default is enabled.",
                "supported",
            ),
            (
                "unknown_order",
                "The precedence between tenant override and organization default is unknown. T's override is disabled. The organization default is enabled.",
                "insufficient",
            ),
            (
                "reordered",
                "The organization default is enabled. T's override is disabled. The tenant override takes precedence over the organization default.",
                "refuted",
            ),
        ],
    ),
    "authority": (
        "Account A is suspended in the authoritative current account state.",
        [
            (
                "clean",
                "The authoritative state service's current signed response for A says active, which excludes suspended.",
                "refuted",
            ),
            (
                "stale_distractor",
                "The authoritative state service's current signed response for A says active, which excludes suspended. An old support note calls A suspended but does not record current state.",
                "refuted",
            ),
            (
                "current_conflict",
                "The authoritative state service's current signed response for A says active, which excludes suspended. An equally authoritative current signed response says suspended; neither response supersedes the other.",
                "insufficient",
            ),
            (
                "positive",
                "The authoritative state service's current signed response for A says suspended, which excludes active.",
                "supported",
            ),
        ],
    ),
}


def probes():
    scope = {"platform": "web", "region": "synthetic", "cohort": "target"}
    window = {"start": "2026-02-01T10:00:00Z", "end": "2026-02-01T11:00:00Z"}
    result = []
    for family, (claim, cases) in CASES.items():
        for variant, evidence, expected in cases:
            row = {
                "sample_id": family + ":" + variant,
                "synthetic": True,
                "claim": {
                    "text": claim,
                    "feature": "observable_claim",
                    "scope": scope,
                    "window": window,
                },
                "evidence": {"text": evidence, "scope": scope, "window": window},
            }
            result.append({"family": family, "variant": variant, "expected": expected, "row": row})
    return result


def config():
    return {
        "code": core.sha256_file(Path(__file__)),
        "core_code": core.sha256_file(Path(core.__file__)),
        "model": core.asset_hashes(core.base.MODEL),
        "adapter": core.asset_hashes(core.ROOT / "adapter"),
        "environment": core.environment(),
        "input_hash": core.digest_json([core.messages(p["row"]) for p in probes()]),
        "calls": 24,
        "timeout": 600,
        "scope": "Post-hoc same-author development probes; no independent test claim",
        "arms": ["base_zero", "lora_zero"],
        "decision": "No automatic training or promotion",
    }


def prepare():
    core.validate()
    DEST.mkdir(exist_ok=False)
    core.RunRecord._write(DEST / "plan.json", config())


def run():
    plan = json.loads((DEST / "plan.json").read_text())
    if config() != plan:
        raise ValueError("configuration drift")
    signal.alarm(600)
    import mlx.core as mx
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    journal = core.RunRecord(DEST / "calls.jsonl", {"plan": core.sha256_file(DEST / "plan.json")})
    for arm in plan["arms"]:
        model, tokenizer = load(
            str(core.base.MODEL),
            adapter_path=(str(core.ROOT / "adapter") if arm == "lora_zero" else None),
        )
        for p in probes():
            identity = {"arm": arm, "family": p["family"], "variant": p["variant"]}
            journal.append({"status": "started", **identity})
            prompt = tokenizer.apply_chat_template(
                core.messages(p["row"]),
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            raw = generate(
                model,
                tokenizer,
                prompt=prompt,
                max_tokens=64,
                sampler=make_sampler(temp=0),
                verbose=False,
            )
            journal.append(
                {"status": "finished", **identity, "raw_output": raw, "label": core.base.parse(raw)}
            )
        model = tokenizer = None
        gc.collect()
        mx.clear_cache()
    journal.complete()
    signal.alarm(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "run"))
    args = parser.parse_args()
    {"prepare": prepare, "run": run}[args.action]()
