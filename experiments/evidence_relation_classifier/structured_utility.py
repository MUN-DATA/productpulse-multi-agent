"""Prospective synthetic development comparison; no training or paid calls."""
# ruff: noqa: E501

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from app.analytics.structured_review import AbsenceClaim, LedgerFact, review_absence
from app.models.evidence import EvidenceEnvelope
from experiments.evidence_relation_classifier import v3_semantic as core

DEST = core.base.ROOT / "outputs/structured-utility-20261124"
ADAPTER_HASH = "d63104cdea53a9f15a62f80f92135a035c507bc26c4ea9ad556a6033e7cd0b8a"


def examples():
    # Explicit mock tool observations, not labels inferred by the model or read from Golden.
    cases = [
        (
            "refund_partial",
            "No refund events are stored for the target window.",
            "A scoped database query returned 3 refund records; collection completeness is unknown.",
            3,
            "refuted",
        ),
        (
            "delivery_delayed",
            "No notification delivery events are stored for the target window.",
            "The collector is delayed. The scoped database query already returned 2 delivery records.",
            2,
            "refuted",
        ),
        (
            "checkout_deleted",
            "No checkout failures are stored for the target window.",
            "Some historical records were purged. One checkout failure remains in this exact window.",
            1,
            "refuted",
        ),
        (
            "rollback_present",
            "No rollback events are stored for the target window.",
            "The scoped query found 4 rollback records. Collection finality has not been established.",
            4,
            "refuted",
        ),
        (
            "refund_empty",
            "No refunds occurred in the target window.",
            "The scoped refund query returned zero records. Collection completeness and finality are unknown.",
            0,
            "insufficient",
        ),
        (
            "delivery_empty",
            "No notification deliveries occurred in the target window.",
            "No delivery records were returned. Collection for this exact window is still delayed.",
            0,
            "insufficient",
        ),
        (
            "checkout_empty",
            "No checkout failures occurred in the target window.",
            "The query returned zero checkout failures, but part of the window's event ledger was purged.",
            0,
            "insufficient",
        ),
        (
            "rollback_empty",
            "No rollbacks occurred in the target window.",
            "A rollback query returned zero records; the collector stopped before the observation window ended.",
            0,
            "insufficient",
        ),
        (
            "preview_only",
            "The pricing update was committed.",
            "The operation only rendered a preview and never committed the pricing update.",
            None,
            "refuted",
        ),
        (
            "revert_done",
            "The banner configuration was restored.",
            "The execution record explicitly confirms the banner configuration was restored successfully.",
            None,
            "supported",
        ),
        (
            "invite_done",
            "The invitation was sent.",
            "The send operation completed successfully and the invitation was sent.",
            None,
            "supported",
        ),
        (
            "export_cancelled",
            "The export job completed.",
            "The export job was cancelled before execution and did not complete.",
            None,
            "refuted",
        ),
    ]
    scope = {"platform": "web", "region": "synthetic", "cohort": "utility-dev"}
    window = {"start": "2026-11-01T00:00:00+00:00", "end": "2026-11-02T00:00:00+00:00"}
    runtime, truth = [], []
    for index, (name, claim, text, count, label) in enumerate(cases, 1):
        case_id = f"PP-SU-D-{index:03}"
        row = {
            "sample_id": case_id,
            "synthetic": True,
            "claim": {
                "text": claim,
                "feature": "observable_claim",
                "scope": scope,
                "window": window,
            },
            "evidence": {"text": text, "scope": scope, "window": window},
        }
        runtime.append(
            {
                "case_id": case_id,
                "family": name,
                "row": row,
                "count": count,
                "route": "absence" if count is not None else "unsupported",
            }
        )
        truth.append({"case_id": case_id, "label": label})
    return runtime, truth


def structured(entry):
    if entry["route"] != "absence":
        return {"label": None, "reason": "unsupported_semantic_contract"}
    row = entry["row"]
    claim = AbsenceClaim(
        subject=entry["case_id"],
        event=entry["family"],
        scope=row["claim"]["scope"],
        **row["claim"]["window"],
    )
    evidence = EvidenceEnvelope(
        evidence_id=entry["case_id"],
        source_type="behavior",
        source_record_ids=["mock-query"],
        observed_start=claim.start,
        observed_end=claim.end,
        collected_at=claim.end,
        scope=claim.scope,
        summary=row["evidence"]["text"],
        evidence_kind="aggregate",
        provenance={"mode": "synthetic_mock_tool"},
        limitations=["Collection not certified."],
    )
    fact = LedgerFact(
        evidence_id=evidence.evidence_id,
        record_ids=evidence.source_record_ids,
        subject=claim.subject,
        event=claim.event,
        count=entry["count"],
        authenticated=True,
        exhaustive=None,
        finalized=None,
    )
    return review_absence(claim, [fact], [evidence]).model_dump()


def prepare():
    core.validate()
    adapter = core.ROOT / "adapter/adapters.safetensors"
    if core.sha256_file(adapter) != ADAPTER_HASH:
        raise ValueError("adapter drift")
    runtime, truth = examples()
    DEST.mkdir(exist_ok=False)
    core.RunRecord._write(DEST / "runtime.json", runtime)
    core.RunRecord._write(DEST / "truth.json", truth)
    plan = {
        "runtime_sha256": core.sha256_file(DEST / "runtime.json"),
        "truth_sha256": core.sha256_file(DEST / "truth.json"),
        "code_sha256": core.sha256_file(Path(__file__)),
        "rule_sha256": core.sha256_file(Path("app/analytics/structured_review.py")),
        "model": core.asset_hashes(core.base.MODEL),
        "adapter_sha256": ADAPTER_HASH,
        "messages_sha256": core.digest_json([core.messages(e["row"]) for e in runtime]),
        "timeout_seconds": 300,
        "max_model_calls": 12,
        "max_tokens": 64,
        "mode": "same-author synthetic development; not independent evaluation",
        "comparison": "Frozen LoRA hints vs structured replacement on supported routes; identical fallback elsewhere",
        "no_training": True,
    }
    core.RunRecord._write(DEST / "plan.json", plan)


def worker():
    # Never loads truth.json. Only runtime observations enter model prompts and rules.
    plan = json.loads((DEST / "plan.json").read_text())
    runtime = json.loads((DEST / "runtime.json").read_text())
    if (
        core.sha256_file(DEST / "runtime.json") != plan["runtime_sha256"]
        or core.sha256_file(Path(__file__)) != plan["code_sha256"]
        or core.sha256_file(Path("app/analytics/structured_review.py")) != plan["rule_sha256"]
        or core.sha256_file(core.ROOT / "adapter/adapters.safetensors") != plan["adapter_sha256"]
        or core.asset_hashes(core.base.MODEL) != plan["model"]
        or core.digest_json([core.messages(e["row"]) for e in runtime]) != plan["messages_sha256"]
    ):
        raise ValueError("frozen configuration drift")
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    journal = core.RunRecord(
        DEST / "calls.jsonl", {"plan_sha256": core.sha256_file(DEST / "plan.json")}
    )
    model, tokenizer = load(str(core.base.MODEL), adapter_path=str(core.ROOT / "adapter"))
    for entry in runtime:
        case_id = entry["case_id"]
        journal.append({"status": "started", "case_id": case_id})
        prompt = tokenizer.apply_chat_template(
            core.messages(entry["row"]),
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
        latency = time.monotonic() - started
        prediction = core.base.parse(raw)
        rule_start = time.monotonic()
        decision = structured(entry)
        rule_latency = time.monotonic() - rule_start
        journal.append(
            {
                "status": "finished",
                "case_id": case_id,
                "raw_output": raw,
                "model_label": prediction,
                "structured": decision,
                "hybrid_label": decision["label"] if decision["label"] else prediction,
                "model_latency_seconds": latency,
                "rule_latency_seconds": rule_latency,
                "input_tokens": len(tokenizer.encode(prompt)),
            }
        )
    journal.complete()


def run():
    with (DEST / "worker.log").open("x") as log:
        try:
            subprocess.run(
                [sys.executable, "-m", __spec__.name, "worker"],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=300,
            )
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
            core.RunRecord._write(DEST / "failure.json", {"error_type": type(exc).__name__})
            raise


def score():
    plan = json.loads((DEST / "plan.json").read_text())
    if core.sha256_file(DEST / "truth.json") != plan["truth_sha256"]:
        raise ValueError("truth drift")
    truth = {r["case_id"]: r["label"] for r in json.loads((DEST / "truth.json").read_text())}
    rows = [json.loads(s) for s in (DEST / "calls.jsonl").read_text().splitlines()]
    finished = {r["case_id"]: r for r in rows if r.get("status") == "finished"}
    report = {
        "independent_test": False,
        "cases": len(truth),
        "completed": len(finished),
        "actual_model_calls_started": sum(r.get("status") == "started" for r in rows),
        "paid_api_calls": 0,
        "arms": {},
        "case_results": [],
    }
    for arm in ("model_label", "hybrid_label"):
        correct = false_abstain = incorrect_decisive = invalid = 0
        for cid, gold in truth.items():
            pred = finished.get(cid, {}).get(arm)
            correct += pred == gold
            false_abstain += pred == "insufficient" and gold != "insufficient"
            incorrect_decisive += pred in ("supported", "refuted") and pred != gold
            invalid += pred not in ("supported", "refuted", "insufficient")
        report["arms"][arm] = dict(
            correct=correct,
            denominator=len(truth),
            unnecessary_insufficient=false_abstain,
            incorrect_decisive=incorrect_decisive,
            invalid_or_missing=invalid,
        )
    report["structured_coverage"] = sum(
        r["structured"]["label"] is not None for r in finished.values()
    )
    for cid, gold in truth.items():
        r = finished.get(cid, {})
        report["case_results"].append(
            {
                "case_id": cid,
                "expected": gold,
                "model": r.get("model_label"),
                "hybrid": r.get("hybrid_label"),
                "structured": r.get("structured"),
            }
        )
    core.RunRecord._write(DEST / "report.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "case_results"}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "worker", "run", "score"])
    globals()[parser.parse_args().action]()
