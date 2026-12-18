from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from . import LABELS

SYSTEM_PROMPT = (
    "/no_think\n"
    "You classify how one evidence item relates to one product hypothesis. "
    "Use only support, contradict, scope_gap, or irrelevant. "
    "Return exactly one JSON object with a single label field and no explanation."
)

BOUNDARY_SYSTEM_PROMPT = (
    "/no_think\n"
    "You classify how one evidence item relates to one product hypothesis. "
    "support means the evidence positively matches the claimed mechanism or outcome "
    "in the target scope; "
    "a failure observed at the mechanism claimed by the hypothesis is support, not contradict. "
    "contradict means same-scope evidence directly weakens the hypothesis, such as "
    "a stable target metric, "
    "a different mechanism, or no recovery after rollback. "
    "scope_gap means the evidence is relevant but does not cover the target platform, "
    "region, cohort, or granularity. "
    "irrelevant means a different feature, outcome, dependency, or non-overlapping time window. "
    "Do not classify from positive or negative wording alone. "
    "Use only support, contradict, scope_gap, or irrelevant. "
    "Return exactly one JSON object with a single label field and no explanation."
)


@dataclass(frozen=True)
class DatasetPaths:
    root: Path

    @property
    def data(self) -> Path:
        return self.root / "data"

    def split(self, name: str) -> Path:
        return self.data / f"{name}.jsonl"

    @property
    def manifest(self) -> Path:
        return self.data / "manifest.json"


def experiment_root() -> Path:
    return Path(__file__).resolve().parents[1]


def normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"invalid JSON at {path}:{line_number}") from error
            rows.append(row)
    return rows


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = read_jsonl(path)
    for line_number, row in enumerate(rows, start=1):
        validate_row(row, path=path, line_number=line_number)
    return rows


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def validate_row(row: dict[str, Any], *, path: Path, line_number: int) -> None:
    required = {
        "sample_id",
        "scenario_family_id",
        "dataset_id",
        "split",
        "synthetic",
        "difficulty",
        "surface_template_id",
        "hypothesis",
        "evidence",
        "label",
        "rationale_code",
    }
    missing = required - row.keys()
    if missing:
        raise ValueError(f"missing {sorted(missing)} at {path}:{line_number}")
    if row["label"] not in LABELS:
        raise ValueError(f"invalid label at {path}:{line_number}")
    if row["synthetic"] is not True:
        raise ValueError(f"PP-FT rows must be marked synthetic at {path}:{line_number}")
    if not isinstance(row["hypothesis"], dict) or not isinstance(row["evidence"], dict):
        raise ValueError(f"hypothesis/evidence must be objects at {path}:{line_number}")


def model_input(row: dict[str, Any]) -> dict[str, Any]:
    """Return the label-free payload shared by few-shot and adapted models."""

    hypothesis = row["hypothesis"]
    evidence = row["evidence"]
    return {
        "hypothesis": {
            "text": hypothesis["text"],
            "feature": hypothesis["feature"],
            "metric": hypothesis["metric"],
            "scope": hypothesis["target_scope"],
            "time_window": hypothesis["time_window"],
        },
        "evidence": {
            "text": evidence["text"],
            "source_type": evidence["source_type"],
            "feature": evidence["feature"],
            "metric": evidence["metric"],
            "scope": evidence["scope"],
            "event_time": evidence["event_time"],
            "limitations": evidence["limitations"],
        },
        "allowed_labels": list(LABELS),
    }


def prompt_text(row: dict[str, Any]) -> str:
    payload = model_input(row)
    return (
        "Classify the relationship of the evidence to the hypothesis. "
        "Use exactly one allowed label. Do not infer causality from timing alone.\n"
        + json.dumps(payload, ensure_ascii=False, sort_keys=True)
    )


def prompt_messages(
    row: dict[str, Any], *, profile: str = "default"
) -> list[dict[str, str]]:
    """Return the shared chat prompt without labels or evaluator-only fields."""

    system_prompt = {
        "default": SYSTEM_PROMPT,
        "boundary-v2": BOUNDARY_SYSTEM_PROMPT,
    }.get(profile)
    if system_prompt is None:
        raise ValueError(f"unknown prompt profile: {profile}")
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt_text(row)},
    ]
