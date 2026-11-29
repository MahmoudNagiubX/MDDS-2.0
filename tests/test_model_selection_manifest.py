"""Validate the safe, versioned metadata contract produced by the training campaign."""

import json
import re
from pathlib import Path


def test_model_selection_manifest_contains_five_verified_model_entries():
    manifest_path = Path(__file__).resolve().parents[1] / "configs" / "model_selection_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    models = manifest["models"]

    assert set(models) == {
        "cardiovascular_catboost",
        "diabetes_catboost",
        "kidney_catboost",
        "brain_efficientnet_b2",
        "brain_unet_resnet34",
    }
    required_fields = {
        "architecture",
        "artifact_path",
        "artifact_sha256",
        "artifact_bytes",
        "input_schema",
        "output_schema",
        "dataset",
        "training_seed",
        "training_run_id",
        "selected_checkpoint",
        "validation_metrics",
        "test_metrics",
        "runtime_dependencies",
        "limitations",
        "deployment_readiness",
        "inference_smoke",
    }
    for entry in models.values():
        assert required_fields.issubset(entry)
        assert re.fullmatch(r"[0-9a-f]{64}", entry["artifact_sha256"])
        assert entry["artifact_bytes"] > 0
        assert entry["training_seed"] == 42
        assert entry["validation_metrics"]
        assert entry["test_metrics"]
        assert entry["inference_smoke"]["artifact_loaded"] is True
        assert entry["inference_smoke"]["artifact_sha256_verified"] is True
