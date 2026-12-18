from __future__ import annotations

import json
import os
from pathlib import Path

# The hub reads these switches during import in some releases, so configure
# them before importing the client. The cache remains local and git-ignored.
ROOT = Path(__file__).resolve().parent
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HOME", str(ROOT.parents[1] / ".model-cache" / "huggingface"))
SELECTION = ROOT / "model-selection.json"


def main() -> int:
    # Import only after the hub transport and cache configuration is fixed.
    from huggingface_hub import snapshot_download

    selection = json.loads(SELECTION.read_text(encoding="utf-8"))
    local_dir = ROOT.parents[1] / selection["local_download"]["cache_path"]
    resolved = snapshot_download(
        repo_id=selection["base_model"],
        revision=selection["revision"],
        local_dir=local_dir,
        max_workers=1,
    )
    print(resolved)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
