"""Reload every selected model in a fresh process and run lightweight smoke tests."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from catboost import CatBoostClassifier, Pool
from PIL import Image

from model_training.brain_tumor.datasets import (
    CLASS_MAPPING,
    ClassificationManifestDataset,
    MANIFEST_ROOT,
    SOURCE_ROOT,
    SegmentationManifestDataset,
)
from model_training.brain_tumor.train_efficientnet_b2 import (
    _gradcam_one,
    build_model as build_classifier,
)
from model_training.brain_tumor.train_segmentation import build_model as build_segmenter
from model_training.training_utils import (
    ARTIFACT_ROOT,
    ROOT,
    json_safe,
    run_environment,
    sha256_file,
    write_json,
)


def _latency(call: Callable[[], Any], device: torch.device | None, measured: int = 30) -> dict[str, Any]:
    for _ in range(5):
        call()
    if device is not None and device.type == "cuda":
        torch.cuda.synchronize(device)
        torch.cuda.reset_peak_memory_stats(device)
    samples = []
    for _ in range(measured):
        started = time.perf_counter()
        call()
        if device is not None and device.type == "cuda":
            torch.cuda.synchronize(device)
        samples.append((time.perf_counter() - started) * 1000.0)
    return {
        "device": torch.cuda.get_device_name(device) if device is not None and device.type == "cuda" else "CPU",
        "warmup_iterations": 5,
        "measured_runs": measured,
        "median_latency_ms": float(statistics.median(samples)),
        "mean_latency_ms": float(statistics.mean(samples)),
        "peak_gpu_memory_bytes": int(torch.cuda.max_memory_allocated(device)) if device is not None and device.type == "cuda" else 0,
    }


def _tabular_example(task: str, metadata: dict[str, Any]) -> tuple[pd.DataFrame, list[str]]:
    schema_path = ROOT / "data/manifests" / task / "feature_schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    features = list(schema["feature_order"])
    categorical = list(schema.get("categorical_features", []))
    train_name = "train_development" if task == "kidney" else "train"
    train = pd.read_csv(ROOT / "data/processed" / task / f"{train_name}.csv")
    row: dict[str, Any] = {}
    for feature in features:
        if feature in categorical:
            mode = train[feature].mode(dropna=False)
            row[feature] = str(mode.iloc[0]) if len(mode) else "__MISSING__"
        else:
            numeric = pd.to_numeric(train[feature], errors="coerce").dropna()
            row[feature] = float(numeric.median()) if len(numeric) else np.nan
    frame = pd.DataFrame([row], columns=features)
    for feature in categorical:
        frame[feature] = frame[feature].fillna("__MISSING__").astype(str)
    if features != metadata["feature_order"]:
        raise ValueError(f"{task}: inference feature schema does not match training metadata.")
    return frame, categorical


def _smoke_catboost(task: str, model_path: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    model = CatBoostClassifier()
    model.load_model(str(model_path))
    if list(model.feature_names_) != metadata["feature_order"]:
        raise ValueError(f"{task}: saved feature order does not match model metadata.")
    features, categorical = _tabular_example(task, metadata)
    pool = Pool(features, cat_features=categorical, feature_names=list(features.columns))
    probability = np.asarray(model.predict_proba(pool), dtype=float)
    shap_values = np.asarray(model.get_feature_importance(data=pool, type="ShapValues"), dtype=float)
    if probability.shape != (1, 2) or not np.isfinite(probability).all():
        raise RuntimeError(f"{task}: invalid prediction output {probability.shape}.")
    if shap_values.shape != (1, len(features.columns) + 1) or not np.isfinite(shap_values).all():
        raise RuntimeError(f"{task}: invalid SHAP output {shap_values.shape}.")
    latency = _latency(lambda: model.predict_proba(pool), device=None, measured=100)
    return {
        "artifact_loaded": True,
        "artifact_sha256_verified": sha256_file(model_path) == metadata["artifact_sha256"],
        "feature_order_verified": True,
        "input_type": "synthetic median/mode feature prototype",
        "output_shape": list(probability.shape),
        "output_finite": True,
        "probability_sum": float(probability.sum()),
        "shap_shape": list(shap_values.shape),
        "shap_finite": True,
        "latency": latency,
    }


def _smoke_classifier(model_path: Path, metadata: dict[str, Any], device: torch.device) -> dict[str, Any]:
    checkpoint = torch.load(model_path, map_location=device, weights_only=False)
    if checkpoint.get("class_mapping") != CLASS_MAPPING:
        raise ValueError("Saved EfficientNet class mapping does not match Phase 03.")
    model = build_classifier(pretrained=False).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    dataset = ClassificationManifestDataset(MANIFEST_ROOT / "classification_validation.csv", training=False)
    image, truth, relative_path = dataset[0]
    batch = image.unsqueeze(0).to(device)

    @torch.no_grad()
    def infer() -> torch.Tensor:
        with torch.autocast("cuda", dtype=torch.float16, enabled=device.type == "cuda"):
            return torch.softmax(model(batch).float(), dim=1)

    probabilities = infer()
    if tuple(probabilities.shape) != (1, 4) or not torch.isfinite(probabilities).all():
        raise RuntimeError(f"EfficientNet produced invalid output shape {tuple(probabilities.shape)}.")
    smoke_dir = ARTIFACT_ROOT / "evaluation" / "inference_smoke"
    gradcam = _gradcam_one(
        model,
        dataset,
        0,
        int(probabilities.argmax(dim=1).item()),
        smoke_dir / "efficientnet_gradcam.png",
        {"predicted": int(probabilities.argmax(dim=1).item())},
        device,
    )
    latency = _latency(infer, device=device, measured=30)
    return {
        "artifact_loaded": True,
        "artifact_sha256_verified": sha256_file(model_path) == metadata["artifact_sha256"],
        "class_mapping_verified": True,
        "input_shape": list(batch.shape),
        "output_shape": list(probabilities.shape),
        "output_finite": True,
        "probability_sum": float(probabilities.sum().item()),
        "fixture_true_class": CLASS_MAPPING[str(truth)],
        "fixture_prediction_class": CLASS_MAPPING[str(int(probabilities.argmax(dim=1).item()))],
        "gradcam": gradcam,
        "latency": latency,
    }


def _smoke_segmentation(model_path: Path, metadata: dict[str, Any], device: torch.device) -> dict[str, Any]:
    checkpoint = torch.load(model_path, map_location=device, weights_only=False)
    model = build_segmenter(pretrained=False).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    dataset = SegmentationManifestDataset(MANIFEST_ROOT / "segmentation_validation.csv", training=False)
    image, _mask, class_index, relative_path = dataset[0]
    batch = image.unsqueeze(0).to(device)
    threshold = float(metadata["validation_threshold_selection"]["threshold"])

    @torch.no_grad()
    def infer() -> torch.Tensor:
        with torch.autocast("cuda", dtype=torch.float16, enabled=device.type == "cuda"):
            return torch.sigmoid(model(batch).float())

    probabilities = infer()
    if tuple(probabilities.shape) != (1, 1, 256, 256) or not torch.isfinite(probabilities).all():
        raise RuntimeError(f"U-Net produced invalid output shape {tuple(probabilities.shape)}.")
    binary = (probabilities[0, 0] >= threshold).to(torch.uint8).cpu().numpy()
    source_image = Image.open(SOURCE_ROOT / relative_path).convert("RGB")
    original_size = source_image.size
    binary_image = Image.fromarray(binary * 255, mode="L").resize(original_size, Image.Resampling.NEAREST)
    smoke_dir = ARTIFACT_ROOT / "evaluation" / "inference_smoke"
    smoke_dir.mkdir(parents=True, exist_ok=True)
    figure_path = smoke_dir / "unet_overlay.png"
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axis = plt.subplots(figsize=(5, 5))
    axis.imshow(source_image)
    axis.imshow(np.asarray(binary_image) >= 128, cmap="Reds", alpha=0.4)
    axis.set_title(f"{CLASS_MAPPING[str(class_index)]} mask overlay (smoke test)")
    axis.axis("off")
    fig.tight_layout()
    fig.savefig(figure_path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    latency = _latency(infer, device=device, measured=30)
    return {
        "artifact_loaded": True,
        "artifact_sha256_verified": sha256_file(model_path) == metadata["artifact_sha256"],
        "input_shape": list(batch.shape),
        "logit_shape": [1, 1, 256, 256],
        "probability_finite": True,
        "binary_mask_values": sorted(np.unique(binary).tolist()),
        "threshold": threshold,
        "original_overlay_size": list(original_size),
        "overlay_path": figure_path.relative_to(ROOT).as_posix(),
        "latency": latency,
    }


def evaluate() -> dict[str, Any]:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model_manifest_path = ROOT / "configs/model_selection_manifest.json"
    if not model_manifest_path.is_file():
        raise FileNotFoundError("Training must finish and create model_selection_manifest.json first.")
    model_manifest = json.loads(model_manifest_path.read_text(encoding="utf-8"))
    results: dict[str, Any] = {"environment": run_environment(), "models": {}}
    tabular_locations = {
        "cardiovascular_catboost": ("cardiovascular", ARTIFACT_ROOT / "models/cardiovascular/heart_model.cbm"),
        "diabetes_catboost": ("diabetes", ARTIFACT_ROOT / "models/diabetes/diabetes_model.cbm"),
        "kidney_catboost": ("kidney", ARTIFACT_ROOT / "models/kidney/kidney_model.cbm"),
    }
    for model_id, (task, path) in tabular_locations.items():
        metadata_path = ARTIFACT_ROOT / "runs/phase04" / task / "model_metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        results["models"][model_id] = _smoke_catboost(task, path, metadata)

    classifier_path = ARTIFACT_ROOT / "models/brain_classification/best_model.pt"
    classifier_metadata = json.loads((ARTIFACT_ROOT / "runs/phase05/brain_classification/model_metadata.json").read_text(encoding="utf-8"))
    results["models"]["brain_efficientnet_b2"] = _smoke_classifier(classifier_path, classifier_metadata, device)
    del classifier_metadata
    if device.type == "cuda":
        torch.cuda.empty_cache()

    segmentation_path = ARTIFACT_ROOT / "models/brain_segmentation/best_model.pt"
    segmentation_metadata = json.loads((ARTIFACT_ROOT / "runs/phase06/brain_segmentation/model_metadata.json").read_text(encoding="utf-8"))
    results["models"]["brain_unet_resnet34"] = _smoke_segmentation(segmentation_path, segmentation_metadata, device)
    results["generated_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    write_json(ARTIFACT_ROOT / "evaluation/inference_smoke.json", results)

    for model_id, smoke_result in results["models"].items():
        entry = model_manifest.get("models", {}).get(model_id)
        if entry is not None:
            entry["inference_smoke"] = smoke_result
    model_manifest["updated_at_utc"] = results["generated_at_utc"]
    write_json(model_manifest_path, model_manifest)
    print(json.dumps(json_safe(results), indent=2))
    return results


def main() -> int:
    evaluate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
