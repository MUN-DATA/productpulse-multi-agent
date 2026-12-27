"""Build a read-only offline viewer from frozen synthetic holdout results."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/evaluation/holdout-v0.1"
OUTPUT = ROOT / "output/productpulse/index.html"


def load_runs(source=SOURCE):
    pairs = {}
    for variant in ("no_reviewer", "single_agent"):
        for path in sorted((source / variant).glob("*/PP-H-???-r?.json")):
            run = json.loads(path.read_text(encoding="utf-8"))
            case, repeat = path.stem.split("-r")
            score = run["deterministic_score"]
            if score["case_id"] != case or run["approach"] != variant:
                raise ValueError(f"Inconsistent result: {path}")
            pair = pairs.setdefault(path.stem, {})
            if variant in pair:
                raise ValueError(f"Duplicate: {path.stem}")
            pair[variant] = {
                key: run[key]
                for key in (
                    "data_snapshot_version",
                    "model_name",
                    "selected_sources",
                    "input_tokens",
                    "output_tokens",
                    "latency_ms",
                    "estimated_cost_usd",
                    "report",
                    "deterministic_score",
                )
            }
            pair[variant]["file"] = path.relative_to(source).as_posix()
    expected = {f"PP-H-{i:03}-r{r}" for i in range(1, 9) for r in range(1, 4)}
    if set(pairs) != expected:
        raise ValueError("Incomplete holdout suite")
    for key, pair in pairs.items():
        if len(pair) != 2 or any(
            len({run[field] for run in pair.values()}) != 1
            for field in ("data_snapshot_version", "model_name")
        ):
            raise ValueError(f"Unpaired result: {key}")
    return pairs


def render(pairs):
    template = Path(__file__).with_name("investigation_demo.html").read_text(encoding="utf-8")
    payload = json.dumps(pairs, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace("/*FROZEN_RUNS*/", payload)


if __name__ == "__main__":
    OUTPUT.parent.mkdir(exist_ok=True, parents=True)
    OUTPUT.write_text(render(load_runs()), encoding="utf-8")
    print(OUTPUT)
