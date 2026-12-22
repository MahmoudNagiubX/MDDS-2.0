"""Download the released tabular models and verify them against the manifest."""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE_URL = os.getenv(
    "MDDS_MODEL_RELEASE_URL",
    "https://github.com/MahmoudNagiubX/MDDS-2.0/releases/download/models-v2.0.0",
)
MODEL_IDS = ("cardiovascular_catboost", "diabetes_catboost", "kidney_catboost")


def main() -> None:
    models = json.loads((ROOT / "configs/model_selection_manifest.json").read_text(encoding="utf-8"))["models"]
    for model_id in MODEL_IDS:
        target = ROOT / models[model_id]["artifact_path"]
        with urllib.request.urlopen(f"{RELEASE_URL}/{target.name}", timeout=60) as response:
            content = response.read()
        if hashlib.sha256(content).hexdigest() != models[model_id]["artifact_sha256"]:
            raise SystemExit(f"Checksum mismatch for {model_id}; refusing to install it.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        print(f"Installed {model_id}")


if __name__ == "__main__":
    main()
