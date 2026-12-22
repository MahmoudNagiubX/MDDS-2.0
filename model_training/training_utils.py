"""Small shared helpers for reproducible MDDS model training and evaluation."""

from __future__ import annotations

import hashlib
import json
import os
import random
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_ROOT = ROOT / "artifacts"
SEED = 42


def seed_everything(seed: int = SEED) -> None:
    """Seed Python, NumPy, and Torch without requiring Torch for tabular work."""
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
    except ImportError:
        pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def json_safe(value: Any) -> Any:
    """Convert common scientific-Python values to plain JSON types."""
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return json_safe(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float):
        return value if np.isfinite(value) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    return value


def write_json(path: Path, data: Any) -> None:
    """Write JSON atomically so an interrupted run cannot leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(json_safe(data), indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def utc_run_id(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"


def wilson_interval(successes: int, total: int, z: float = 1.96) -> list[float] | None:
    """A small-sample Wilson interval for a binomial proportion."""
    if total <= 0:
        return None
    rate = successes / total
    denominator = 1.0 + z * z / total
    center = (rate + z * z / (2.0 * total)) / denominator
    half = z * np.sqrt(rate * (1.0 - rate) / total + z * z / (4.0 * total**2)) / denominator
    return [max(0.0, float(center - half)), min(1.0, float(center + half))]


def binary_metrics(
    y_true: Sequence[int], probabilities: Sequence[float], threshold: float = 0.5
) -> dict[str, Any]:
    """Calculate binary screening metrics with class 1 treated as positive."""
    from sklearn.metrics import (
        accuracy_score,
        average_precision_score,
        balanced_accuracy_score,
        brier_score_loss,
        confusion_matrix,
        f1_score,
        precision_score,
        roc_auc_score,
    )

    truth = np.asarray(y_true, dtype=np.int64).reshape(-1)
    probability = np.asarray(probabilities, dtype=np.float64).reshape(-1)
    if len(truth) != len(probability) or not len(truth):
        raise ValueError("Binary labels and scores must be non-empty and equal length.")
    if not np.isfinite(probability).all() or ((probability < 0) | (probability > 1)).any():
        raise ValueError("Binary probabilities must be finite values in [0, 1].")
    prediction = (probability >= threshold).astype(np.int64)
    tn, fp, fn, tp = confusion_matrix(truth, prediction, labels=[0, 1]).ravel()
    specificity = float(tn / (tn + fp)) if tn + fp else 0.0
    sensitivity = float(tp / (tp + fn)) if tp + fn else 0.0
    auc = float(roc_auc_score(truth, probability)) if np.unique(truth).size == 2 else None
    average_precision = (
        float(average_precision_score(truth, probability))
        if np.unique(truth).size == 2
        else None
    )
    result: dict[str, Any] = {
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(truth, prediction)),
        "balanced_accuracy": float(balanced_accuracy_score(truth, prediction)),
        "precision_positive": float(precision_score(truth, prediction, zero_division=0)),
        "sensitivity_recall_positive": sensitivity,
        "specificity_negative_recall": specificity,
        "f1_positive": float(f1_score(truth, prediction, zero_division=0)),
        "roc_auc": auc,
        "average_precision": average_precision,
        "brier_score_raw_model_probability": float(brier_score_loss(truth, probability)),
        "confusion_matrix_labels_0_1": [[int(tn), int(fp)], [int(fn), int(tp)]],
        "expected_calibration_error_15_bins": binary_ece(truth, probability, bins=15),
    }
    result["accuracy_95_ci_wilson"] = wilson_interval(int(tp + tn), int(len(truth)))
    result["sensitivity_95_ci_wilson"] = wilson_interval(int(tp), int(tp + fn))
    result["specificity_95_ci_wilson"] = wilson_interval(int(tn), int(tn + fp))
    return result


def binary_ece(y_true: Sequence[int], probabilities: Sequence[float], bins: int = 15) -> float:
    truth = np.asarray(y_true, dtype=np.int64)
    probability = np.asarray(probabilities, dtype=np.float64)
    edges = np.linspace(0.0, 1.0, bins + 1)
    total = max(len(truth), 1)
    ece = 0.0
    for index in range(bins):
        selected = (probability >= edges[index]) & (
            probability <= edges[index + 1] if index == bins - 1 else probability < edges[index + 1]
        )
        if selected.any():
            ece += selected.sum() / total * abs(
                float(probability[selected].mean()) - float(truth[selected].mean())
            )
    return float(ece)


def select_sensitivity_threshold(
    y_true: Sequence[int], probabilities: Sequence[float], target_sensitivity: float = 0.80
) -> dict[str, Any]:
    """Pick the highest validation-only threshold that reaches target sensitivity."""
    truth = np.asarray(y_true, dtype=np.int64)
    probability = np.asarray(probabilities, dtype=np.float64)
    if len(truth) != len(probability) or not len(truth):
        raise ValueError("Threshold selection requires non-empty, equally sized labels and scores.")
    if not np.isfinite(probability).all() or ((probability < 0) | (probability > 1)).any():
        raise ValueError("Threshold selection received scores outside finite [0, 1].")
    if not (0.0 < target_sensitivity <= 1.0):
        raise ValueError("Target sensitivity must be in (0, 1].")
    sorted_indices = np.argsort(probability, kind="stable")
    sorted_probability = probability[sorted_indices]
    sorted_truth = truth[sorted_indices]
    positive_suffix = np.cumsum(sorted_truth[::-1] == 1)[::-1]
    unique_thresholds = np.unique(np.concatenate(([0.0], probability)))
    feasible: list[tuple[float, float, float]] = []
    total_positive = int((truth == 1).sum())
    total_negative = int((truth == 0).sum())
    for threshold in unique_thresholds:
        start = int(np.searchsorted(sorted_probability, threshold, side="left"))
        predicted_count = len(truth) - start
        true_positive = int(positive_suffix[start]) if start < len(truth) else 0
        false_positive = predicted_count - true_positive
        sensitivity = true_positive / total_positive if total_positive else 0.0
        specificity = (total_negative - false_positive) / total_negative if total_negative else 0.0
        if sensitivity >= target_sensitivity:
            feasible.append((specificity, float(threshold), sensitivity))
    if not feasible:
        raise ValueError("No validation threshold reaches the requested sensitivity.")
    specificity, threshold, sensitivity = max(feasible, key=lambda row: (row[0], row[1]))
    return {
        "threshold": threshold,
        "selection_rule": f"highest threshold with validation sensitivity >= {target_sensitivity:.2f}",
        "target_sensitivity": float(target_sensitivity),
        "validation_sensitivity": sensitivity,
        "validation_specificity": specificity,
    }


def multiclass_metrics(y_true: Sequence[int], probabilities: np.ndarray, class_count: int) -> dict[str, Any]:
    from sklearn.metrics import (
        accuracy_score,
        classification_report,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    truth = np.asarray(y_true, dtype=np.int64)
    probability = np.asarray(probabilities, dtype=np.float64)
    if probability.shape != (len(truth), class_count):
        raise ValueError(f"Expected N×{class_count} probabilities, got {probability.shape}.")
    if not np.isfinite(probability).all():
        raise ValueError("Multiclass probabilities contain non-finite values.")
    prediction = probability.argmax(axis=1)
    labels = list(range(class_count))
    report = classification_report(
        truth, prediction, labels=labels, output_dict=True, zero_division=0
    )
    try:
        auc = float(roc_auc_score(truth, probability, labels=labels, multi_class="ovr", average="macro"))
    except ValueError:
        auc = None
    one_hot = np.eye(class_count, dtype=np.float64)[truth]
    return {
        "sample_count": int(len(truth)),
        "accuracy": float(accuracy_score(truth, prediction)),
        "macro_precision": float(precision_score(truth, prediction, labels=labels, average="macro", zero_division=0)),
        "macro_recall": float(recall_score(truth, prediction, labels=labels, average="macro", zero_division=0)),
        "macro_f1": float(f1_score(truth, prediction, labels=labels, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(truth, prediction, labels=labels, average="weighted", zero_division=0)),
        "roc_auc_ovr_macro": auc,
        "brier_score_multiclass_raw_probability": float(np.mean(np.sum((probability - one_hot) ** 2, axis=1))),
        "expected_calibration_error_max_confidence_15_bins": multiclass_ece(truth, probability, bins=15),
        "per_class": {str(index): report[str(index)] for index in labels},
        "confusion_matrix_labels_class_index": confusion_matrix(truth, prediction, labels=labels).tolist(),
        "decision_rule": "argmax of softmax probabilities",
    }


def multiclass_ece(y_true: Sequence[int], probabilities: np.ndarray, bins: int = 15) -> float:
    truth = np.asarray(y_true, dtype=np.int64)
    probability = np.asarray(probabilities, dtype=np.float64)
    confidence = probability.max(axis=1)
    correct = probability.argmax(axis=1) == truth
    edges = np.linspace(0.0, 1.0, bins + 1)
    total = max(len(truth), 1)
    value = 0.0
    for index in range(bins):
        selected = (confidence >= edges[index]) & (
            confidence <= edges[index + 1] if index == bins - 1 else confidence < edges[index + 1]
        )
        if selected.any():
            value += selected.sum() / total * abs(
                float(confidence[selected].mean()) - float(correct[selected].mean())
            )
    return float(value)


def per_image_segmentation_scores(
    probabilities: np.ndarray, masks: np.ndarray, threshold: float
) -> tuple[np.ndarray, np.ndarray]:
    """Return per-image foreground Dice and IoU; both-empty images score one."""
    predicted = np.asarray(probabilities) >= threshold
    target = np.asarray(masks).astype(bool)
    if predicted.shape != target.shape or predicted.ndim < 3:
        raise ValueError("Segmentation predictions and masks must have matching N×H×W shapes.")
    axes = tuple(range(1, predicted.ndim))
    intersection = np.logical_and(predicted, target).sum(axis=axes, dtype=np.int64)
    predicted_sum = predicted.sum(axis=axes, dtype=np.int64)
    target_sum = target.sum(axis=axes, dtype=np.int64)
    union = predicted_sum + target_sum - intersection
    dice_denom = predicted_sum + target_sum
    dice = np.divide(2 * intersection, dice_denom, out=np.ones_like(intersection, dtype=np.float64), where=dice_denom != 0)
    iou = np.divide(intersection, union, out=np.ones_like(intersection, dtype=np.float64), where=union != 0)
    return dice, iou


def select_segmentation_threshold(
    probabilities: np.ndarray, masks: np.ndarray,
    candidates: Sequence[float] = (0.3, 0.4, 0.5, 0.6, 0.7),
) -> dict[str, Any]:
    rows = []
    for threshold in candidates:
        dice, iou = per_image_segmentation_scores(probabilities, masks, float(threshold))
        rows.append({"threshold": float(threshold), "mean_per_image_dice": float(dice.mean()), "mean_per_image_iou": float(iou.mean())})
    best = max(rows, key=lambda row: (row["mean_per_image_dice"], -abs(row["threshold"] - 0.5)))
    return {"threshold": best["threshold"], "selection_rule": "highest validation mean per-image foreground Dice; ties prefer 0.5", "validation_grid": rows}


def segmentation_metrics(probabilities: np.ndarray, masks: np.ndarray, threshold: float) -> dict[str, Any]:
    predicted = np.asarray(probabilities) >= threshold
    target = np.asarray(masks).astype(bool)
    if predicted.shape != target.shape or predicted.ndim < 3:
        raise ValueError("Segmentation predictions and masks must have matching N×H×W shapes.")
    tp = int(np.logical_and(predicted, target).sum())
    fp = int(np.logical_and(predicted, ~target).sum())
    fn = int(np.logical_and(~predicted, target).sum())
    tn = int(np.logical_and(~predicted, ~target).sum())
    per_image_dice, per_image_iou = per_image_segmentation_scores(probabilities, target, threshold)
    global_dice = (2 * tp / (2 * tp + fp + fn)) if 2 * tp + fp + fn else 1.0
    global_iou = (tp / (tp + fp + fn)) if tp + fp + fn else 1.0
    return {
        "sample_count": int(target.shape[0]),
        "empty_target_images": int((target.reshape(target.shape[0], -1).sum(axis=1) == 0).sum()),
        "foreground_positive_mask_count": int((target.reshape(target.shape[0], -1).sum(axis=1) > 0).sum()),
        "threshold": float(threshold),
        "mean_per_image_foreground_dice": float(per_image_dice.mean()),
        "std_per_image_foreground_dice": float(per_image_dice.std(ddof=0)),
        "mean_per_image_foreground_iou": float(per_image_iou.mean()),
        "global_foreground_dice": float(global_dice),
        "global_foreground_iou": float(global_iou),
        "pixel_precision": float(tp / (tp + fp)) if tp + fp else 0.0,
        "pixel_recall_sensitivity": float(tp / (tp + fn)) if tp + fn else 0.0,
        "pixel_specificity": float(tn / (tn + fp)) if tn + fp else 0.0,
        "pixel_confusion_counts": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "averaging": "mean and standard deviation of per-image foreground scores; global scores aggregate all pixels",
        "empty_mask_policy": "both-empty gives Dice/IoU 1; one-empty gives 0 for that image",
    }


def model_manifest_path() -> Path:
    return ROOT / "configs" / "model_selection_manifest.json"


def update_model_selection_manifest(model_id: str, entry: dict[str, Any]) -> None:
    path = model_manifest_path()
    current = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
        "campaign": "MDDS Phases 04-06",
        "updated_at_utc": None,
        "models": {},
    }
    current.setdefault("models", {})[model_id] = json_safe(entry)
    current["updated_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_json(path, current)


def run_environment() -> dict[str, Any]:
    import catboost
    import pandas
    import sklearn
    import torch
    import torchvision

    data: dict[str, Any] = {
        "python": os.sys.version.split()[0],
        "catboost": catboost.__version__,
        "numpy": np.__version__,
        "pandas": pandas.__version__,
        "scikit_learn": sklearn.__version__,
        "torch": torch.__version__,
        "torchvision": torchvision.__version__,
        "cuda_runtime": torch.version.cuda,
        "cuda_available": bool(torch.cuda.is_available()),
        "device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
    }
    return data
