"""Fit temperature scaling on validation data and report untouched split metrics.

This evaluates classification uncertainty within the available BRISC domain. It
does not validate rejection of CT, photographs, screenshots, or other OOD inputs.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import torch
from scipy.optimize import minimize_scalar
from torch.utils.data import DataLoader

from app.core.managers.selected_model_manager import selected_model_manager
from model_training.brain_tumor.datasets import CLASS_MAPPING, ClassificationManifestDataset, MANIFEST_ROOT


def _softmax(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    values = logits / temperature
    values = values - values.max(axis=1, keepdims=True)
    exp = np.exp(values)
    return exp / exp.sum(axis=1, keepdims=True)


def _ece(confidence: np.ndarray, correct: np.ndarray, bins: int = 15) -> float:
    boundaries = np.linspace(0.0, 1.0, bins + 1)
    total = len(confidence)
    if total == 0:
        return 0.0
    error = 0.0
    for index in range(bins):
        selected = (confidence > boundaries[index]) & (confidence <= boundaries[index + 1])
        if selected.any():
            error += float(selected.mean()) * abs(float(correct[selected].mean()) - float(confidence[selected].mean()))
    return float(error)


def _metrics(y_true: np.ndarray, probabilities: np.ndarray, threshold: float | None = None) -> dict[str, Any]:
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score, precision_score, recall_score

    predicted = probabilities.argmax(axis=1)
    confidence = probabilities.max(axis=1)
    correct = predicted == y_true
    accepted = np.ones(len(y_true), dtype=bool) if threshold is None else confidence >= threshold
    one_hot = np.eye(len(CLASS_MAPPING), dtype=np.float64)[y_true]
    per_class = {}
    for class_index, class_name in enumerate(CLASS_MAPPING.values()):
        mask = y_true == class_index
        per_class[class_name] = {
            "support": int(mask.sum()),
            "precision": float(precision_score(y_true, predicted, labels=[class_index], average="micro", zero_division=0)),
            "recall": float(recall_score(y_true, predicted, labels=[class_index], average="micro", zero_division=0)),
            "f1": float(f1_score(y_true, predicted, labels=[class_index], average="micro", zero_division=0)),
            "coverage": float(accepted[mask].mean()) if mask.any() else None,
        }
    try:
        from sklearn.metrics import log_loss

        nll = float(log_loss(y_true, probabilities, labels=list(range(len(CLASS_MAPPING)))))
    except ValueError:
        nll = None
    accepted_count = int(accepted.sum())
    return {
        "sample_count": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, predicted)),
        "macro_precision": float(precision_score(y_true, predicted, average="macro", zero_division=0)),
        "macro_recall": float(recall_score(y_true, predicted, average="macro", zero_division=0)),
        "macro_f1": float(f1_score(y_true, predicted, average="macro", zero_division=0)),
        "negative_log_likelihood": nll,
        "multiclass_brier_score": float(np.square(probabilities - one_hot).sum(axis=1).mean()),
        "expected_calibration_error_15_bins": _ece(confidence, correct),
        "confusion_matrix": confusion_matrix(y_true, predicted, labels=list(range(len(CLASS_MAPPING)))).tolist(),
        "selective": {
            "threshold": threshold,
            "accepted_count": accepted_count,
            "coverage": float(accepted.mean()) if len(accepted) else 0.0,
            "accuracy_on_accepted": float(correct[accepted].mean()) if accepted_count else None,
        },
        "per_class": per_class,
    }


def _collect_logits(model, manifest: Path, batch_size: int) -> tuple[np.ndarray, np.ndarray]:
    dataset = ClassificationManifestDataset(manifest, training=False, size=260)
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False, num_workers=0)
    device = next(model.parameters()).device
    all_logits: list[np.ndarray] = []
    all_labels: list[np.ndarray] = []
    with torch.inference_mode():
        for images, labels, _paths in loader:
            logits = model(images.to(device)).float().cpu().numpy()
            if logits.ndim != 2 or logits.shape[1] != len(CLASS_MAPPING) or not np.isfinite(logits).all():
                raise RuntimeError("Classifier returned invalid logits during calibration evaluation.")
            all_logits.append(logits)
            all_labels.append(labels.numpy())
    return np.concatenate(all_logits), np.concatenate(all_labels)


def _select_threshold(probabilities: np.ndarray, labels: np.ndarray) -> float:
    """Choose validation threshold with maximal coverage and >=99.9% accepted accuracy."""
    confidence = probabilities.max(axis=1)
    correct = probabilities.argmax(axis=1) == labels
    candidates = np.unique(confidence)
    eligible: list[tuple[float, float]] = []
    for threshold in candidates:
        accepted = confidence >= threshold
        if accepted.sum() < max(20, math.ceil(len(labels) * 0.2)):
            continue
        if float(correct[accepted].mean()) >= 0.999:
            eligible.append((float(accepted.mean()), float(threshold)))
    if not eligible:
        raise RuntimeError("No validation selective threshold met the prespecified accuracy/coverage rule.")
    return max(eligible)[1]


def evaluate(batch_size: int = 32) -> dict[str, Any]:
    model, _device, metadata = selected_model_manager.get_torch_model("brain_efficientnet_b2")
    validation_path = MANIFEST_ROOT / "classification_validation.csv"
    test_path = MANIFEST_ROOT / "classification_test_clean.csv"
    if not validation_path.is_file() or not test_path.is_file():
        raise FileNotFoundError("Expected BRISC validation and duplicate-clean test manifests.")

    validation_logits, validation_labels = _collect_logits(model, validation_path, batch_size)
    test_logits, test_labels = _collect_logits(model, test_path, batch_size)
    fit = minimize_scalar(
        lambda log_temperature: float(torch.nn.functional.cross_entropy(
            torch.from_numpy(validation_logits.astype(np.float64) / math.exp(float(log_temperature))),
            torch.from_numpy(validation_labels.astype(np.int64)),
        )),
        bounds=(-3.0, 3.0),
        method="bounded",
        options={"xatol": 1e-8},
    )
    temperature = float(math.exp(fit.x))
    validation_probabilities = _softmax(validation_logits, temperature)
    test_probabilities = _softmax(test_logits, temperature)
    threshold = _select_threshold(validation_probabilities, validation_labels)

    return {
        "source": "BRISC 2025 local classification manifests",
        "model_id": "brain_efficientnet_b2",
        "model_version": metadata["training_run_id"],
        "artifact_sha256": metadata["artifact_sha256"],
        "class_mapping": CLASS_MAPPING,
        "preprocessing": "RGB, bilinear resize 260x260, ImageNet mean/std; ClassificationManifestDataset(training=False)",
        "temperature": temperature,
        "selective_acceptance_threshold": threshold,
        "threshold_rule": "Highest validation coverage with at least 99.9% accuracy among accepted samples and at least 20% validation coverage.",
        "validation": {
            "raw": _metrics(validation_labels, _softmax(validation_logits)),
            "temperature_scaled": _metrics(validation_labels, validation_probabilities, threshold),
        },
        "duplicate_clean_test_once": {
            "raw": _metrics(test_labels, _softmax(test_logits)),
            "temperature_scaled": _metrics(test_labels, test_probabilities, threshold),
        },
        "limitations": [
            "BRISC metadata has no trustworthy patient IDs; patient-level independence is not established.",
            "The duplicate-clean test belongs to the same dataset source and is not external clinical validation.",
            "Temperature scaling and selective rejection are not OOD detectors and do not establish clinical probability.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = evaluate(max(1, min(args.batch_size, 128)))
    serialized = json.dumps(report, indent=2, allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)


if __name__ == "__main__":
    main()
