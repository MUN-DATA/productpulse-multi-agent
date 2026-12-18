"""Optional offline report review with a killable local-model process; no DB or API writes."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from app.analytics.statement_review import FactCitation, review_known_facts
from app.models.diagnosis import DiagnosisReport
from app.models.evidence import EvidenceEnvelope
from experiments.evidence_relation_classifier import v3_semantic as core


def parse_input(path):
    request = json.loads(path.read_text())
    if set(request) != {"report", "evidence", "citations"}:
        raise ValueError("unexpected input fields")
    report = DiagnosisReport.model_validate(request["report"])
    evidence = [EvidenceEnvelope.model_validate(e) for e in request["evidence"]]
    citations = [FactCitation.model_validate(c) for c in request["citations"]]
    if len(citations) > 8:
        raise ValueError("at most eight explicit fact/evidence pairs")
    review_known_facts(report, evidence, citations, lambda *_: "insufficient", max_calls=0)
    return report, evidence, citations


def model_row(statement, evidence):
    # Original frozen model expects these exact scope dimensions; never invent missing values.
    scope = evidence.scope
    if set(scope) != {"platform", "region", "cohort"} or not all(
        isinstance(v, str) and v.strip() for v in scope.values()
    ):
        raise ValueError("unsupported evidence scope; explicit adapter required")
    if evidence.observed_start.utcoffset() is None or evidence.observed_end.utcoffset() is None:
        raise ValueError("timezone required")
    if evidence.observed_end < evidence.observed_start:
        raise ValueError("invalid observation window")
    window = {
        "start": evidence.observed_start.isoformat(),
        "end": evidence.observed_end.isoformat(),
    }
    return {
        "sample_id": "shadow",
        "synthetic": True,
        "claim": {
            "text": statement,
            "feature": "observable_claim",
            "scope": scope,
            "window": window,
        },
        "evidence": {"text": evidence.summary, "scope": scope, "window": window},
    }


def worker(source, target):
    report, evidence, citations = parse_input(source)
    core.validate()
    adapter = core.ROOT / "adapter/adapters.safetensors"
    if core.sha256_file(adapter) != (
        "d63104cdea53a9f15a62f80f92135a035c507bc26c4ea9ad556a6033e7cd0b8a"
    ):
        raise ValueError("nominated adapter drift")
    by_id = {e.evidence_id: e for e in evidence}
    for c in citations:
        core.messages(model_row(report.known_facts[c.fact_index], by_id[c.evidence_id]))
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(str(core.base.MODEL), adapter_path=str(adapter.parent))
    records = []

    def classify(statement, item):
        messages = core.messages(model_row(statement, item))
        prompt = tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
        raw = generate(
            model,
            tokenizer,
            prompt=prompt,
            max_tokens=64,
            sampler=make_sampler(temp=0),
            verbose=False,
        )
        records.append(
            {
                "evidence_id": item.evidence_id,
                "raw_output": raw,
                "messages_sha256": core.digest_json(messages),
            }
        )
        return core.base.parse(raw)

    review = review_known_facts(report, evidence, citations, classify)
    core.RunRecord._write(
        target,
        {
            "review": review.model_dump(),
            "model_outputs": records,
            "adapter_sha256": core.sha256_file(adapter),
        },
    )


def run(source, output):
    report, evidence, citations = parse_input(source)
    journal = core.RunRecord(
        output,
        {
            "input_sha256": core.sha256_file(source),
            "timeout_seconds": 180,
            "max_calls": 8,
            "mode": "offline_shadow_not_production",
        },
    )
    journal.append({"status": "started"})
    with tempfile.TemporaryDirectory(prefix="productpulse-shadow-") as temporary:
        snapshot = Path(temporary) / "input.json"
        snapshot.write_text(
            json.dumps(
                {
                    "report": report.model_dump(mode="json"),
                    "evidence": [e.model_dump(mode="json") for e in evidence],
                    "citations": [c.model_dump() for c in citations],
                }
            )
        )
        target = Path(temporary) / "result.json"
        try:
            subprocess.run(
                [sys.executable, "-m", __spec__.name, "worker", str(snapshot), str(target)],
                timeout=180,
                check=True,
                capture_output=True,
            )
            result = json.loads(target.read_text())
            journal.append({"status": "finished", **result})
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as error:
            journal.append(
                {
                    "status": "failed",
                    "reason": type(error).__name__,
                    "review": "Model unavailable; inspect original evidence manually",
                }
            )
            journal.complete()
            raise
    journal.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("run", "worker"))
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    {"run": run, "worker": worker}[args.action](args.input, args.output)
