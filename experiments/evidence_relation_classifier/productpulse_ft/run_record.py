"""Exclusive, durable prediction journals. Missing completion means incomplete run."""

import hashlib
import json
import os
import platform
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .schema import sha256_file


def digest_json(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def asset_hashes(directory):
    root = Path(directory).resolve(strict=True)
    files = sorted(p for p in root.rglob("*") if p.is_file() and ".cache" not in p.parts)
    if not files:
        raise ValueError(f"empty model asset directory: {root}")
    return {str(p.relative_to(root)): sha256_file(p) for p in files}


def environment():
    result = {"python": platform.python_version()}
    for package in ("mlx", "mlx-lm", "transformers", "tokenizers"):
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


class RunRecord:
    def __init__(self, output, metadata):
        self.output = Path(output)
        self.directory = Path(str(output) + ".run")
        self.output.parent.mkdir(parents=True, exist_ok=True)
        # Atomic reservation; a failed/interrupted reservation is intentionally retained.
        self.directory.mkdir()
        with self.output.open("x", encoding="utf-8"):
            pass
        self._write(self.directory / "manifest.json", metadata)
        self.count = 0

    @staticmethod
    def _write(path, value):
        with path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def append(self, value):
        with self.output.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.count += 1

    def complete(self):
        self._write(
            self.directory / "completed.json",
            {
                "predictions": self.count,
                "output_sha256": sha256_file(self.output),
            },
        )
