"""Lazy, checksum-verified access to the five frozen Phase 04-06 models."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MANIFEST_PATH = PROJECT_ROOT / "configs" / "model_selection_manifest.json"
EXPECTED_CLASS_MAPPING = {
    "0": "glioma",
    "1": "meningioma",
    "2": "no_tumor",
    "3": "pituitary",
}


class SelectedModelManager:
    """Cache trusted model instances; verify each artifact before first load."""

    def __init__(self, manifest_path: Path = MANIFEST_PATH) -> None:
        self.manifest_path = Path(manifest_path)
        self._models: dict[str, Any] = {}
        self._failures: dict[str, str] = {}
        self._manifest_cache: dict[str, Any] | None = None
        self._verified: set[str] = set()

    @property
    def artifact_root(self) -> Path:
        configured = os.getenv("MDDS_SELECTED_MODEL_DIR")
        if not configured:
            return PROJECT_ROOT
        path = Path(configured).expanduser()
        return path if path.is_absolute() else PROJECT_ROOT / path

    def manifest(self) -> dict[str, Any]:
        if self._manifest_cache is None:
            try:
                self._manifest_cache = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as error:
                raise RuntimeError("The selected model manifest is unavailable or invalid.") from error
        return self._manifest_cache

    def model_metadata(self, model_id: str) -> dict[str, Any]:
        try:
            return self.manifest()["models"][model_id]
        except (KeyError, TypeError) as error:
            raise RuntimeError("The requested selected model is not configured.") from error

    def artifact_path(self, model_id: str) -> Path:
        relative = Path(self.model_metadata(model_id)["artifact_path"])
        candidate = (self.artifact_root / relative).resolve()
        root = self.artifact_root.resolve()
        try:
            candidate.relative_to(root)
        except ValueError as error:
            raise RuntimeError("The selected model artifact path is invalid.") from error
        return candidate

    def _verify_artifact(self, model_id: str) -> Path:
        path = self.artifact_path(model_id)
        metadata = self.model_metadata(model_id)
        if not path.is_file():
            raise RuntimeError(f"Selected model artifact is missing: {model_id}.")
        expected_size = metadata.get("artifact_bytes")
        if expected_size and path.stat().st_size != int(expected_size):
            raise RuntimeError(f"Selected model artifact size does not match its manifest: {model_id}.")
        if model_id not in self._verified:
            digest = hashlib.sha256()
            with path.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() != metadata.get("artifact_sha256"):
                raise RuntimeError(f"Selected model artifact checksum does not match its manifest: {model_id}.")
            self._verified.add(model_id)
        return path

    def get_catboost(self, model_id: str):
        if model_id not in {"cardiovascular_catboost", "diabetes_catboost", "kidney_catboost"}:
            raise RuntimeError("The requested model is not a CatBoost model.")
        if model_id in self._models:
            return self._models[model_id]
        try:
            from catboost import CatBoostClassifier

            model = CatBoostClassifier()
            model.load_model(str(self._verify_artifact(model_id)))
            expected = self.model_metadata(model_id)["input_schema"]["features"]
            actual = list(model.feature_names_ or [])
            if actual and actual != expected:
                raise RuntimeError(f"Feature schema mismatch for {model_id}.")
            self._models[model_id] = model
            self._failures.pop(model_id, None)
            return model
        except Exception as error:
            self._failures[model_id] = type(error).__name__
            if isinstance(error, RuntimeError):
                raise
            raise RuntimeError(f"Selected model is unavailable: {model_id}.") from error

    def get_torch_model(self, model_id: str):
        if model_id not in {"brain_efficientnet_b2", "brain_unet_resnet34"}:
            raise RuntimeError("The requested model is not a supported brain model.")
        if model_id in self._models:
            return self._models[model_id]
        try:
            import torch

            if model_id == "brain_efficientnet_b2":
                from model_training.brain_tumor.train_efficientnet_b2 import build_model

                expected_architecture = "EfficientNet-B2"
            else:
                from model_training.brain_tumor.train_segmentation import build_model

                expected_architecture = "U-Net/ResNet34"

            path = self._verify_artifact(model_id)
            checkpoint = torch.load(path, map_location="cpu", weights_only=True)
            metadata = self.model_metadata(model_id)
            if checkpoint.get("architecture") != expected_architecture:
                raise RuntimeError(f"Architecture metadata mismatch for {model_id}.")
            if checkpoint.get("class_mapping") != EXPECTED_CLASS_MAPPING:
                raise RuntimeError(f"Class mapping mismatch for {model_id}.")
            if model_id == "brain_efficientnet_b2" and metadata.get("output_schema", {}).get("classes") != EXPECTED_CLASS_MAPPING:
                raise RuntimeError("Classifier class mapping differs from the selected model manifest.")
            model = build_model(pretrained=False)
            model.load_state_dict(checkpoint["model_state_dict"], strict=True)
            device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            model.to(device)
            model.eval()
            self._models[model_id] = (model, device, metadata)
            self._failures.pop(model_id, None)
            return self._models[model_id]
        except Exception as error:
            self._failures[model_id] = type(error).__name__
            if isinstance(error, RuntimeError):
                raise
            raise RuntimeError(f"Selected model is unavailable: {model_id}.") from error

    def readiness(self) -> dict[str, str]:
        specs = {
            "cardiovascular_catboost": ("catboost",),
            "diabetes_catboost": ("catboost",),
            "kidney_catboost": ("catboost",),
            "brain_efficientnet_b2": ("torch", "torchvision"),
            "brain_unet_resnet34": ("torch", "torchvision", "segmentation_models_pytorch"),
        }
        result: dict[str, str] = {}
        for model_id, modules in specs.items():
            if model_id in self._failures:
                result[model_id] = "failed"
                continue
            if model_id in self._models:
                result[model_id] = "ready"
                continue
            try:
                path = self.artifact_path(model_id)
                self.model_metadata(model_id)
            except RuntimeError:
                result[model_id] = "failed"
                continue
            if not path.is_file():
                result[model_id] = "missing"
            elif any(importlib.util.find_spec(module) is None for module in modules):
                result[model_id] = "dependency_unavailable"
            else:
                result[model_id] = "not_loaded"
        return result


selected_model_manager = SelectedModelManager()
