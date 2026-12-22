"""Fine-tune ImageNet EfficientNet-B2 on the prepared BRISC classification splits."""

from __future__ import annotations

import json
import os
import random
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from PIL import Image
from sklearn.metrics import confusion_matrix, roc_curve
from torch.utils.data import DataLoader
from torchvision.models import EfficientNet_B2_Weights, efficientnet_b2

from model_training.brain_tumor.datasets import (
    CLASS_MAPPING,
    ClassificationManifestDataset,
    MANIFEST_ROOT,
    SOURCE_ROOT,
)
from model_training.training_utils import (
    ARTIFACT_ROOT,
    ROOT,
    SEED,
    multiclass_metrics,
    run_environment,
    seed_everything,
    sha256_file,
    update_model_selection_manifest,
    write_json,
)


IMAGE_SIZE = 260
BATCH_SIZE = 8
MAX_EPOCHS = 35
HEAD_WARMUP_EPOCHS = 3
EARLY_STOPPING_PATIENCE = 7
NUM_WORKERS = 0
CPU_THREAD_LIMIT = 4
CLASS_NAMES = [CLASS_MAPPING[str(index)] for index in range(4)]
WEIGHTS_ENUM = EfficientNet_B2_Weights.IMAGENET1K_V1


def build_model(pretrained: bool = True) -> nn.Module:
    weights = WEIGHTS_ENUM if pretrained else None
    model = efficientnet_b2(weights=weights)
    input_features = model.classifier[1].in_features
    model.classifier[1] = nn.Linear(input_features, len(CLASS_NAMES))
    return model


def _loader(manifest: Path, training: bool, batch_size: int) -> DataLoader:
    dataset = ClassificationManifestDataset(manifest, training=training, size=IMAGE_SIZE)
    generator = torch.Generator().manual_seed(SEED)
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=training,
        num_workers=NUM_WORKERS,
        pin_memory=torch.cuda.is_available(),
        generator=generator if training else None,
        drop_last=False,
    )


def _atomic_torch_save(data: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    torch.save(data, temporary)
    os.replace(temporary, path)


def _set_stage(model: nn.Module, warmup: bool) -> None:
    for parameter in model.features.parameters():
        parameter.requires_grad = not warmup
    for parameter in model.classifier.parameters():
        parameter.requires_grad = True
    if warmup:
        # Frozen BatchNorm layers must not update their running statistics.
        model.features.eval()


def _make_optimizer(model: nn.Module, stage: str) -> torch.optim.Optimizer:
    if stage == "head_warmup":
        return torch.optim.AdamW(model.classifier.parameters(), lr=3e-4, weight_decay=1e-4)
    return torch.optim.AdamW(
        [
            {"params": model.features.parameters(), "lr": 3e-5},
            {"params": model.classifier.parameters(), "lr": 1e-4},
        ],
        weight_decay=1e-4,
    )


def _stage_for_epoch(epoch: int) -> str:
    return "head_warmup" if epoch < HEAD_WARMUP_EPOCHS else "fine_tuning"


def _set_random_state(checkpoint: dict[str, Any]) -> None:
    random.setstate(checkpoint["python_rng_state"])
    np.random.set_state(checkpoint["numpy_rng_state"])
    torch.set_rng_state(checkpoint["torch_rng_state"].cpu())
    if torch.cuda.is_available() and checkpoint.get("cuda_rng_state") is not None:
        torch.cuda.set_rng_state_all([state.cpu() for state in checkpoint["cuda_rng_state"]])


def _save_history(history: list[dict[str, Any]], path: Path) -> None:
    pd.DataFrame(history).to_csv(path, index=False)


def _run_train_epoch(
    model: nn.Module,
    loader: DataLoader,
    optimizer: torch.optim.Optimizer,
    scaler: torch.amp.GradScaler,
    criterion: nn.Module,
    device: torch.device,
) -> dict[str, float]:
    model.train()
    if all(not parameter.requires_grad for parameter in model.features.parameters()):
        model.features.eval()
    total_loss = 0.0
    total = 0
    correct = 0
    all_truth: list[int] = []
    all_prediction: list[int] = []
    for images, labels, _ in loader:
        images = images.to(device, non_blocking=True)
        labels = labels.to(device, non_blocking=True)
        optimizer.zero_grad(set_to_none=True)
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            logits = model(images)
            loss = criterion(logits, labels)
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        scaler.step(optimizer)
        scaler.update()

        batch_size = int(labels.size(0))
        total_loss += float(loss.detach().item()) * batch_size
        predictions = logits.detach().argmax(dim=1)
        correct += int((predictions == labels).sum().item())
        total += batch_size
        all_truth.extend(labels.detach().cpu().tolist())
        all_prediction.extend(predictions.cpu().tolist())
    if total == 0:
        raise RuntimeError("The classifier training loader produced no batches.")
    from sklearn.metrics import f1_score

    return {
        "loss": total_loss / total,
        "accuracy": correct / total,
        "macro_f1": float(f1_score(all_truth, all_prediction, labels=list(range(4)), average="macro", zero_division=0)),
    }


@torch.no_grad()
def predict_loader(
    model: nn.Module, loader: DataLoader, device: torch.device
) -> tuple[np.ndarray, np.ndarray, list[str], float]:
    model.eval()
    truth: list[int] = []
    probabilities: list[np.ndarray] = []
    paths: list[str] = []
    loss_total = 0.0
    count = 0
    criterion = nn.CrossEntropyLoss()
    for images, labels, relative_paths in loader:
        images = images.to(device, non_blocking=True)
        labels_device = labels.to(device, non_blocking=True)
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            logits = model(images)
            loss = criterion(logits, labels_device)
        probability = torch.softmax(logits.float(), dim=1)
        if not torch.isfinite(probability).all():
            raise RuntimeError("Classifier produced non-finite probabilities.")
        truth.extend(labels.tolist())
        probabilities.extend(probability.cpu().numpy())
        paths.extend(list(relative_paths))
        batch_count = int(labels.size(0))
        loss_total += float(loss.item()) * batch_count
        count += batch_count
    return np.asarray(truth, dtype=np.int64), np.asarray(probabilities, dtype=np.float64), paths, loss_total / max(count, 1)


def _plot_history(history: list[dict[str, Any]], output_dir: Path) -> None:
    frame = pd.DataFrame(history)
    for metric, title, filename in [
        ("loss", "EfficientNet-B2 loss", "loss.png"),
        ("accuracy", "EfficientNet-B2 accuracy", "accuracy.png"),
        ("validation_macro_f1", "EfficientNet-B2 validation macro F1", "validation_macro_f1.png"),
    ]:
        fig, axis = plt.subplots(figsize=(7, 4))
        axis.plot(frame["epoch"], frame[f"train_{metric}" if metric != "validation_macro_f1" else "validation_macro_f1"], label="Training" if metric != "validation_macro_f1" else "Validation")
        if metric != "validation_macro_f1":
            axis.plot(frame["epoch"], frame[f"validation_{metric}"], label="Validation")
        axis.set(xlabel="Epoch", ylabel=metric.replace("_", " "), title=title)
        axis.legend()
        fig.tight_layout()
        fig.savefig(output_dir / filename, dpi=150)
        plt.close(fig)


def _plot_multiclass(y_true: np.ndarray, probabilities: np.ndarray, output_dir: Path, label: str) -> None:
    from sklearn.calibration import calibration_curve
    from sklearn.metrics import precision_recall_curve, roc_curve

    output_dir.mkdir(parents=True, exist_ok=True)
    prediction = probabilities.argmax(axis=1)
    matrix = confusion_matrix(y_true, prediction, labels=list(range(4)))
    fig, axis = plt.subplots(figsize=(6, 5))
    image = axis.imshow(matrix, cmap="Blues")
    fig.colorbar(image, ax=axis)
    axis.set(xticks=range(4), yticks=range(4), xticklabels=CLASS_NAMES, yticklabels=CLASS_NAMES,
             xlabel="Predicted class", ylabel="True class", title=f"{label} confusion matrix")
    plt.setp(axis.get_xticklabels(), rotation=25, ha="right")
    for (row, column), value in np.ndenumerate(matrix):
        axis.text(column, row, str(value), ha="center", va="center")
    fig.tight_layout()
    fig.savefig(output_dir / "confusion_matrix.png", dpi=150)
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(6, 5))
    calibration_rows = []
    for index, class_name in enumerate(CLASS_NAMES):
        binary_truth = (y_true == index).astype(int)
        if np.unique(binary_truth).size < 2:
            continue
        fpr, tpr, _ = roc_curve(binary_truth, probabilities[:, index])
        axis.plot(fpr, tpr, label=f"{class_name} (AUC={np.trapezoid(tpr, fpr):.3f})")
        observed, predicted = calibration_curve(binary_truth, probabilities[:, index], n_bins=10, strategy="uniform")
        calibration_rows.append((class_name, observed, predicted))
    axis.plot([0, 1], [0, 1], "--", color="grey")
    axis.set(xlabel="False positive rate", ylabel="True positive rate", title=f"{label} one-vs-rest ROC")
    axis.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(output_dir / "roc_ovr.png", dpi=150)
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(6, 5))
    axis.plot([0, 1], [0, 1], "--", color="grey", label="Ideal")
    for class_name, observed, predicted in calibration_rows:
        axis.plot(predicted, observed, marker="o", label=class_name)
    axis.set(xlabel="Mean predicted class probability", ylabel="Observed class fraction", title=f"{label} per-class calibration")
    axis.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(output_dir / "calibration.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(9, 7))
    for index, axis in enumerate(axes.ravel()):
        binary_truth = (y_true == index).astype(int)
        precision, recall, _ = precision_recall_curve(binary_truth, probabilities[:, index])
        axis.plot(recall, precision)
        axis.axhline(float(binary_truth.mean()), color="grey", linestyle="--")
        axis.set(title=CLASS_NAMES[index], xlabel="Recall", ylabel="Precision")
    fig.suptitle(f"{label} one-vs-rest precision-recall")
    fig.tight_layout()
    fig.savefig(output_dir / "precision_recall_ovr.png", dpi=150)
    plt.close(fig)


def _gradcam_one(
    model: nn.Module,
    dataset: ClassificationManifestDataset,
    index: int,
    target_class: int,
    output_path: Path,
    label_info: dict[str, Any],
    device: torch.device,
) -> dict[str, Any]:
    import torch.nn.functional as F

    image_tensor, true_class, relative_path = dataset[index]
    activations: dict[str, torch.Tensor] = {}

    def save_activation(_module: nn.Module, _inputs: tuple[Any, ...], output: torch.Tensor) -> None:
        output.retain_grad()
        activations["value"] = output

    hook = model.features[-1].register_forward_hook(save_activation)
    model.eval()
    model.zero_grad(set_to_none=True)
    logits = model(image_tensor.unsqueeze(0).to(device))
    logits[0, target_class].backward()
    hook.remove()
    activation = activations["value"]
    gradient = activation.grad
    if gradient is None:
        raise RuntimeError("Grad-CAM did not receive feature-map gradients.")
    weights = gradient.mean(dim=(2, 3), keepdim=True)
    cam = torch.relu((weights * activation).sum(dim=1, keepdim=True))
    cam = F.interpolate(cam, size=(IMAGE_SIZE, IMAGE_SIZE), mode="bilinear", align_corners=False)[0, 0]
    cam = cam.detach()
    cam = cam - cam.min()
    if float(cam.max().item()) > 0:
        cam = cam / cam.max()
    cam_array = cam.cpu().numpy()
    if not np.isfinite(cam_array).all():
        raise RuntimeError("Grad-CAM returned non-finite values.")

    source_image = Image.open(SOURCE_ROOT / relative_path).convert("RGB").resize((IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BILINEAR)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(5, 5))
    axis.imshow(source_image)
    axis.imshow(cam_array, cmap="jet", alpha=0.42, vmin=0.0, vmax=1.0)
    axis.axis("off")
    axis.set_title(
        f"true={CLASS_NAMES[true_class]}, predicted={CLASS_NAMES[label_info['predicted']]}, Grad-CAM={CLASS_NAMES[target_class]}"
    )
    fig.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return {
        "relative_image_path": relative_path,
        "true_class": CLASS_NAMES[true_class],
        "predicted_class": CLASS_NAMES[label_info["predicted"]],
        "explanation_class": CLASS_NAMES[target_class],
        "correct": bool(label_info["predicted"] == true_class),
        "heatmap_shape": [IMAGE_SIZE, IMAGE_SIZE],
        "heatmap_min": float(cam_array.min()),
        "heatmap_max": float(cam_array.max()),
        "overlay_path": output_path.relative_to(ROOT).as_posix(),
    }


def _save_gradcam_examples(
    model: nn.Module,
    validation_dataset: ClassificationManifestDataset,
    truth: np.ndarray,
    probability: np.ndarray,
    paths: list[str],
    output_dir: Path,
    device: torch.device,
) -> list[dict[str, Any]]:
    predictions = probability.argmax(axis=1)
    chosen: list[tuple[int, str]] = []
    for class_index in range(4):
        correct = np.flatnonzero((truth == class_index) & (predictions == class_index))
        incorrect = np.flatnonzero((truth == class_index) & (predictions != class_index))
        if len(correct):
            chosen.append((int(correct[0]), "correct"))
        if len(incorrect):
            chosen.append((int(incorrect[0]), "incorrect"))
    metadata = []
    for index, outcome in chosen:
        prediction = int(predictions[index])
        filename = f"true_{CLASS_NAMES[int(truth[index])]}_pred_{CLASS_NAMES[prediction]}_{outcome}.png"
        metadata.append(
            _gradcam_one(
                model,
                validation_dataset,
                index,
                prediction,
                output_dir / filename,
                {"predicted": prediction},
                device,
            )
        )
    write_json(output_dir / "gradcam_examples.json", {
        "selection": "first correct and first incorrect validation example per true class where available",
        "examples": metadata,
        "interpretation_limit": "Grad-CAM is a coarse model attention visualization, not a tumor segmentation mask or clinical explanation.",
    })
    return metadata


def _save_checkpoint(
    path: Path,
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    scheduler: Any,
    scaler: torch.amp.GradScaler,
    epoch: int,
    stage: str,
    best_f1: float,
    best_loss: float,
    best_epoch: int,
    patience_count: int,
    history: list[dict[str, Any]],
    config_hash: str,
) -> None:
    _atomic_torch_save(
        {
            "architecture": "EfficientNet-B2",
            "model_state_dict": model.state_dict(),
            "optimizer_state_dict": optimizer.state_dict(),
            "scheduler_state_dict": scheduler.state_dict() if scheduler is not None else None,
            "scaler_state_dict": scaler.state_dict(),
            "epoch": epoch,
            "stage": stage,
            "best_validation_macro_f1": best_f1,
            "best_validation_loss": best_loss,
            "best_epoch": best_epoch,
            "patience_count": patience_count,
            "history": history,
            "config_hash": config_hash,
            "python_rng_state": random.getstate(),
            "numpy_rng_state": np.random.get_state(),
            "torch_rng_state": torch.get_rng_state(),
            "cuda_rng_state": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
        },
        path,
    )


def _plot_multiclass_training_history(history: list[dict[str, Any]], output_dir: Path) -> None:
    frame = pd.DataFrame(history)
    if frame.empty:
        return
    output_dir.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(7, 4))
    axis.plot(frame.epoch, frame.train_loss, label="Train loss")
    axis.plot(frame.epoch, frame.validation_loss, label="Validation loss")
    axis.set(xlabel="Epoch", ylabel="Cross-entropy", title="EfficientNet-B2 loss")
    axis.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "loss.png", dpi=150)
    plt.close(fig)
    fig, axis = plt.subplots(figsize=(7, 4))
    axis.plot(frame.epoch, frame.train_accuracy, label="Train accuracy")
    axis.plot(frame.epoch, frame.validation_accuracy, label="Validation accuracy")
    axis.set(xlabel="Epoch", ylabel="Accuracy", title="EfficientNet-B2 accuracy")
    axis.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "accuracy.png", dpi=150)
    plt.close(fig)
    fig, axis = plt.subplots(figsize=(7, 4))
    axis.plot(frame.epoch, frame.validation_macro_f1, label="Validation macro F1")
    axis.set(xlabel="Epoch", ylabel="Macro F1", title="Checkpoint-selection metric")
    axis.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "validation_macro_f1.png", dpi=150)
    plt.close(fig)


def train(resume: bool = True) -> dict[str, Any]:
    initial_cpu_threads = torch.get_num_threads()
    torch.set_num_threads(CPU_THREAD_LIMIT)
    seed_everything(SEED)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available; the selected GPU training run cannot start.")
    device = torch.device("cuda")
    run_dir = ARTIFACT_ROOT / "runs/phase05/brain_classification"
    model_dir = ARTIFACT_ROOT / "models/brain_classification"
    run_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)
    best_path = model_dir / "best_model.pt"
    last_path = model_dir / "last_checkpoint.pt"
    metadata_path = run_dir / "model_metadata.json"
    if metadata_path.is_file() and best_path.is_file():
        previous = json.loads(metadata_path.read_text(encoding="utf-8"))
        if previous.get("status") == "complete" and previous.get("artifact_sha256") == sha256_file(best_path):
            print("EfficientNet-B2: verified completed model exists; skipping retraining")
            return previous

    class_manifest = json.loads((MANIFEST_ROOT / "class_mapping.json").read_text(encoding="utf-8"))
    if class_manifest != CLASS_MAPPING:
        raise ValueError("The class map is not the Phase 03 verified class order.")
    train_manifest = MANIFEST_ROOT / "classification_train.csv"
    validation_manifest = MANIFEST_ROOT / "classification_validation.csv"
    clean_test_manifest = MANIFEST_ROOT / "classification_test_clean.csv"
    official_test_manifest = MANIFEST_ROOT / "classification_test_official.csv"
    train_loader = _loader(train_manifest, training=True, batch_size=BATCH_SIZE)
    validation_loader = _loader(validation_manifest, training=False, batch_size=BATCH_SIZE)
    validation_dataset = validation_loader.dataset

    started = time.perf_counter()
    model = build_model(pretrained=True).to(device)
    optimizer: torch.optim.Optimizer | None = None
    scheduler: Any = None
    scaler = torch.amp.GradScaler("cuda", enabled=True)
    criterion = nn.CrossEntropyLoss()
    history: list[dict[str, Any]] = []
    start_epoch = 0
    best_f1 = -1.0
    best_loss = float("inf")
    best_epoch = -1
    patience_count = 0
    config = {
        "architecture": "EfficientNet-B2",
        "weights": WEIGHTS_ENUM.name,
        "weights_url": WEIGHTS_ENUM.url,
        "image_size": IMAGE_SIZE,
        "batch_size": BATCH_SIZE,
        "max_epochs": MAX_EPOCHS,
        "head_warmup_epochs": HEAD_WARMUP_EPOCHS,
        "warmup_learning_rate": 3e-4,
        "backbone_learning_rate": 3e-5,
        "classifier_learning_rate": 1e-4,
        "weight_decay": 1e-4,
        "optimizer": "AdamW",
        "loss": "CrossEntropyLoss on logits",
        "checkpoint_metric": "validation macro F1",
        "early_stopping_patience": EARLY_STOPPING_PATIENCE,
        "mixed_precision": "CUDA float16 autocast and GradScaler",
        "num_workers": NUM_WORKERS,
        "torch_intraop_threads": CPU_THREAD_LIMIT,
        "random_seed": SEED,
        "class_mapping": CLASS_MAPPING,
    }
    config_hash = __import__("hashlib").sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    legacy_config = dict(config)
    legacy_config.pop("torch_intraop_threads")
    legacy_config_hash = __import__("hashlib").sha256(
        json.dumps(legacy_config, sort_keys=True).encode()
    ).hexdigest()
    write_json(run_dir / "training_config.json", config)

    if resume and last_path.is_file():
        checkpoint = torch.load(last_path, map_location=device, weights_only=False)
        if checkpoint.get("config_hash") not in {config_hash, legacy_config_hash}:
            raise ValueError("Existing checkpoint configuration differs; preserve it and use a separate run directory.")
        model.load_state_dict(checkpoint["model_state_dict"])
        history = checkpoint["history"]
        for row in history:
            row.setdefault("torch_intraop_threads", initial_cpu_threads)
        start_epoch = int(checkpoint["epoch"]) + 1
        best_f1 = float(checkpoint["best_validation_macro_f1"])
        best_loss = float(checkpoint["best_validation_loss"])
        best_epoch = int(checkpoint["best_epoch"])
        patience_count = int(checkpoint["patience_count"])
        _set_random_state(checkpoint)
        print(f"Resuming EfficientNet-B2 after epoch {start_epoch}.")

    no_improvement_stop = patience_count >= EARLY_STOPPING_PATIENCE
    if no_improvement_stop:
        print("Saved checkpoint already met the early-stopping patience; running final evaluation without another epoch.")
    epochs_to_run = () if no_improvement_stop else range(start_epoch, MAX_EPOCHS)
    for epoch in epochs_to_run:
        stage = _stage_for_epoch(epoch)
        _set_stage(model, warmup=stage == "head_warmup")
        if optimizer is None or (epoch == HEAD_WARMUP_EPOCHS and start_epoch <= HEAD_WARMUP_EPOCHS):
            optimizer = _make_optimizer(model, stage)
            scheduler = None
            if stage == "fine_tuning":
                scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
                    optimizer, T_max=MAX_EPOCHS - HEAD_WARMUP_EPOCHS, eta_min=1e-6
                )
        if resume and last_path.is_file() and epoch == start_epoch:
            checkpoint = torch.load(last_path, map_location=device, weights_only=False)
            if checkpoint.get("stage") == stage:
                optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
                if scheduler is not None and checkpoint.get("scheduler_state_dict") is not None:
                    scheduler.load_state_dict(checkpoint["scheduler_state_dict"])
                scaler.load_state_dict(checkpoint["scaler_state_dict"])

        epoch_generator = torch.Generator().manual_seed(SEED + epoch)
        epoch_loader = DataLoader(
            train_loader.dataset,
            batch_size=BATCH_SIZE,
            shuffle=True,
            num_workers=NUM_WORKERS,
            pin_memory=True,
            generator=epoch_generator,
            drop_last=False,
        )
        if device.type == "cuda":
            torch.cuda.reset_peak_memory_stats(device)
        train_metrics = _run_train_epoch(model, epoch_loader, optimizer, scaler, criterion, device)
        y_validation, p_validation, _, validation_loss = predict_loader(model, validation_loader, device)
        validation_metrics = multiclass_metrics(y_validation, p_validation, class_count=4)
        current_f1 = float(validation_metrics["macro_f1"])
        improved = current_f1 > best_f1 or (
            np.isclose(current_f1, best_f1) and validation_loss < best_loss
        )
        if improved:
            best_f1 = current_f1
            best_loss = validation_loss
            best_epoch = epoch
            patience_count = 0
            _atomic_torch_save(
                {
                    "architecture": "EfficientNet-B2",
                    "model_state_dict": model.state_dict(),
                    "class_mapping": CLASS_MAPPING,
                    "input_size": IMAGE_SIZE,
                    "pretrained_weights": WEIGHTS_ENUM.name,
                    "selected_epoch": epoch,
                    "validation_macro_f1": current_f1,
                    "validation_loss": validation_loss,
                },
                best_path,
            )
        else:
            patience_count += 1

        if scheduler is not None:
            scheduler.step()
        peak_memory = int(torch.cuda.max_memory_allocated(device)) if device.type == "cuda" else 0
        row = {
            "epoch": epoch + 1,
            "stage": stage,
            "train_loss": train_metrics["loss"],
            "train_accuracy": train_metrics["accuracy"],
            "train_macro_f1": train_metrics["macro_f1"],
            "validation_loss": validation_loss,
            "validation_accuracy": validation_metrics["accuracy"],
            "validation_macro_f1": current_f1,
            "validation_macro_recall": validation_metrics["macro_recall"],
            "learning_rate_backbone": optimizer.param_groups[0]["lr"],
            "learning_rate_classifier": optimizer.param_groups[-1]["lr"],
            "peak_gpu_memory_bytes": peak_memory,
            "torch_intraop_threads": torch.get_num_threads(),
        }
        history.append(row)
        _save_history(history, run_dir / "training_history.csv")
        _save_checkpoint(
            last_path, model, optimizer, scheduler, scaler, epoch, stage,
            best_f1, best_loss, best_epoch, patience_count, history, config_hash,
        )
        print(
            f"epoch={epoch + 1:02d}/{MAX_EPOCHS} stage={stage} "
            f"train_loss={train_metrics['loss']:.4f} val_loss={validation_loss:.4f} "
            f"val_macro_f1={current_f1:.4f} best={best_f1:.4f}@{best_epoch + 1} "
            f"peak_vram={peak_memory / (1024**3):.2f}GiB"
        )
        if patience_count >= EARLY_STOPPING_PATIENCE:
            print(f"Early stopping after epoch {epoch + 1}; best validation macro F1 is epoch {best_epoch + 1}.")
            no_improvement_stop = True
            break

    if not best_path.is_file():
        raise RuntimeError("Training ended without a validation-selected best checkpoint.")
    best_checkpoint = torch.load(best_path, map_location=device, weights_only=False)
    model.load_state_dict(best_checkpoint["model_state_dict"])
    model.eval()
    validation_metrics = multiclass_metrics(*predict_loader(model, validation_loader, device)[:2], class_count=4)
    clean_loader = _loader(clean_test_manifest, training=False, batch_size=BATCH_SIZE)
    official_loader = _loader(official_test_manifest, training=False, batch_size=BATCH_SIZE)
    clean_truth, clean_probabilities, _, clean_loss = predict_loader(model, clean_loader, device)
    official_truth, official_probabilities, _, official_loss = predict_loader(model, official_loader, device)
    clean_metrics = multiclass_metrics(clean_truth, clean_probabilities, 4)
    official_metrics = multiclass_metrics(official_truth, official_probabilities, 4)
    clean_metrics["cross_entropy_loss"] = clean_loss
    official_metrics["cross_entropy_loss"] = official_loss

    plot_dir = run_dir / "plots"
    _plot_multiclass_training_history(history, plot_dir)
    _plot_multiclass(clean_truth, clean_probabilities, plot_dir / "test_clean", "BRISC duplicate-controlled clean test")
    _plot_multiclass(official_truth, official_probabilities, plot_dir / "test_official", "BRISC official test")
    val_truth, val_probabilities, val_paths, _ = predict_loader(model, validation_loader, device)
    validation_dataset = validation_loader.dataset
    gradcam_examples = _save_gradcam_examples(
        model, validation_dataset, val_truth, val_probabilities, val_paths,
        run_dir / "gradcam_validation", device,
    )
    split_files = [train_manifest, validation_manifest, clean_test_manifest, official_test_manifest]
    dataset_registry = json.loads((ROOT / "configs/dataset_manifest.json").read_text(encoding="utf-8"))["datasets"]["brisc2025"]
    elapsed = time.perf_counter() - started
    peak_gpu = max((int(item.get("peak_gpu_memory_bytes", 0)) for item in history), default=0)
    metadata = {
        "status": "complete",
        "run_id": f"phase05-brain-classification-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}",
        "model_id": "brain_efficientnet_b2",
        "architecture": "torchvision.models.efficientnet_b2",
        "pretrained_weights": {"name": WEIGHTS_ENUM.name, "url": WEIGHTS_ENUM.url, "license": "Torchvision ImageNet-1K model weights; see upstream Torchvision model documentation."},
        "artifact_path": best_path.relative_to(ROOT).as_posix(),
        "artifact_sha256": sha256_file(best_path),
        "artifact_bytes": best_path.stat().st_size,
        "dataset": {"name": dataset_registry["name"], "source_version": dataset_registry["source_version"], "source_sha256": dataset_registry["source_sha256"]},
        "split_manifest_sha256": {path.stem: sha256_file(path) for path in split_files},
        "class_mapping": CLASS_MAPPING,
        "input_preprocessing": json.loads((MANIFEST_ROOT / "image_preprocessing.json").read_text(encoding="utf-8"))["classifier"],
        "training_seed": SEED,
        "training_configuration": config,
        "selected_checkpoint": {"epoch": int(best_checkpoint["selected_epoch"]) + 1, "validation_macro_f1": float(best_checkpoint["validation_macro_f1"]), "validation_loss": float(best_checkpoint["validation_loss"])},
        "validation_metrics": validation_metrics,
        "test_metrics": {"duplicate_controlled_clean": clean_metrics, "official_partition": official_metrics},
        "decision_rule": "argmax over softmax outputs; no separate class threshold",
        "calibration": "raw softmax reliability measured; no calibration mapping was fitted",
        "gradcam": {"layer": "model.features[-1]", "examples": len(gradcam_examples), "selection_split": "validation", "limitations": "coarse attention visualization, not segmentation or clinical explanation"},
        "training_duration_seconds": float(elapsed),
        "torch_intraop_thread_history": {
            str(item["epoch"]): int(item["torch_intraop_threads"]) for item in history
        },
        "peak_gpu_memory_bytes": peak_gpu,
        "device": torch.cuda.get_device_name(device),
        "runtime_dependencies": run_environment(),
        "early_stopped": no_improvement_stop,
        "patient_level_independence": "not established; source provides no trustworthy patient identifiers",
        "clinical_validity": "not established",
    }
    write_json(metadata_path, metadata)
    update_model_selection_manifest("brain_efficientnet_b2", {
        "disease_module": "brain_tumor_classification",
        "architecture": "EfficientNet-B2",
        "artifact_path": metadata["artifact_path"],
        "artifact_sha256": metadata["artifact_sha256"],
        "artifact_bytes": metadata["artifact_bytes"],
        "input_schema": metadata["input_preprocessing"],
        "output_schema": {"classes": CLASS_MAPPING, "score": "raw softmax output"},
        "dataset": metadata["dataset"],
        "split_sha256": metadata["split_manifest_sha256"],
        "training_seed": SEED,
        "training_run_id": metadata["run_id"],
        "selected_checkpoint": metadata["selected_checkpoint"],
        "validation_metrics": validation_metrics,
        "test_metrics": metadata["test_metrics"],
        "threshold_calibration_metadata": metadata["calibration"],
        "runtime_dependencies": metadata["runtime_dependencies"],
        "limitations": ["No patient IDs; duplicate-controlled partitions are not patient-level independent."],
        "deployment_readiness": "research artifact; requires inference integration and clinical review",
    })
    print(json.dumps({"selected_checkpoint": metadata["selected_checkpoint"], "clean_test": clean_metrics, "official_test": official_metrics, "artifact": metadata["artifact_path"], "duration_seconds": round(elapsed, 1), "peak_gpu_memory_gib": round(peak_gpu / (1024**3), 2)}, indent=2))
    return metadata


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-resume", action="store_true", help="Start a fresh run; existing checkpoints are preserved but not loaded.")
    args = parser.parse_args()
    train(resume=not args.no_resume)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
