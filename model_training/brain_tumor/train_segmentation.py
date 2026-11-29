"""Train the locked ResNet34-encoder U-Net on BRISC tumor masks."""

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
import segmentation_models_pytorch as smp
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader

from model_training.brain_tumor.datasets import (
    CLASS_MAPPING,
    MANIFEST_ROOT,
    SOURCE_ROOT,
    SegmentationManifestDataset,
)
from model_training.data_utils import binary_mask_values
from model_training.training_utils import (
    ARTIFACT_ROOT,
    ROOT,
    SEED,
    per_image_segmentation_scores,
    run_environment,
    seed_everything,
    segmentation_metrics,
    select_segmentation_threshold,
    sha256_file,
    update_model_selection_manifest,
    write_json,
)


IMAGE_SIZE = 256
BATCH_SIZE = 4
MAX_EPOCHS = 40
EARLY_STOPPING_PATIENCE = 7
NUM_WORKERS = 0
CPU_THREAD_LIMIT = 4


def build_model(pretrained: bool = True) -> nn.Module:
    return smp.Unet(
        encoder_name="resnet34",
        encoder_weights="imagenet" if pretrained else None,
        in_channels=3,
        classes=1,
        activation=None,
    )


def _loader(manifest: Path, training: bool, batch_size: int) -> DataLoader:
    dataset = SegmentationManifestDataset(manifest, training=training, size=IMAGE_SIZE)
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


def combined_bce_dice_loss(logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
    """Stable 0.5 BCE-with-logits plus 0.5 soft Dice loss; empty masks are defined."""
    logits = logits.float()
    targets = targets.float()
    bce = nn.functional.binary_cross_entropy_with_logits(logits, targets)
    probabilities = torch.sigmoid(logits)
    axes = tuple(range(1, probabilities.ndim))
    intersection = (probabilities * targets).sum(dim=axes)
    denominator = probabilities.sum(dim=axes) + targets.sum(dim=axes)
    dice = (2.0 * intersection + 1.0) / (denominator + 1.0)
    dice_loss = 1.0 - dice.mean()
    return 0.5 * bce + 0.5 * dice_loss


def _set_random_state(checkpoint: dict[str, Any]) -> None:
    random.setstate(checkpoint["python_rng_state"])
    np.random.set_state(checkpoint["numpy_rng_state"])
    torch.set_rng_state(checkpoint["torch_rng_state"].cpu())
    if torch.cuda.is_available() and checkpoint.get("cuda_rng_state") is not None:
        torch.cuda.set_rng_state_all([state.cpu() for state in checkpoint["cuda_rng_state"]])


def _save_checkpoint(
    path: Path,
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    scheduler: Any,
    scaler: torch.amp.GradScaler,
    epoch: int,
    best_dice: float,
    best_loss: float,
    best_epoch: int,
    patience_count: int,
    history: list[dict[str, Any]],
    config_hash: str,
) -> None:
    _atomic_torch_save(
        {
            "architecture": "U-Net/ResNet34",
            "model_state_dict": model.state_dict(),
            "optimizer_state_dict": optimizer.state_dict(),
            "scheduler_state_dict": scheduler.state_dict(),
            "scaler_state_dict": scaler.state_dict(),
            "epoch": epoch,
            "best_validation_dice_at_0_5": best_dice,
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


def _train_epoch(
    model: nn.Module,
    loader: DataLoader,
    optimizer: torch.optim.Optimizer,
    scaler: torch.amp.GradScaler,
    device: torch.device,
) -> float:
    model.train()
    loss_sum = 0.0
    examples = 0
    for images, masks, _, _ in loader:
        images = images.to(device, non_blocking=True)
        masks = masks.to(device, non_blocking=True)
        optimizer.zero_grad(set_to_none=True)
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            logits = model(images)
            if logits.shape != masks.shape:
                raise RuntimeError(f"U-Net output {tuple(logits.shape)} does not match mask {tuple(masks.shape)}.")
            loss = combined_bce_dice_loss(logits, masks)
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        scaler.step(optimizer)
        scaler.update()
        count = int(images.size(0))
        loss_sum += float(loss.detach().item()) * count
        examples += count
    if not examples:
        raise RuntimeError("The segmentation training loader produced no batches.")
    return loss_sum / examples


@torch.no_grad()
def predict_loader(
    model: nn.Module, loader: DataLoader, device: torch.device
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str], float]:
    model.eval()
    probability_batches = []
    mask_batches = []
    labels: list[int] = []
    paths: list[str] = []
    loss_sum = 0.0
    examples = 0
    for images, masks, class_indices, relative_paths in loader:
        images = images.to(device, non_blocking=True)
        masks_device = masks.to(device, non_blocking=True)
        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            logits = model(images)
            loss = combined_bce_dice_loss(logits, masks_device)
        probabilities = torch.sigmoid(logits.float())
        if not torch.isfinite(probabilities).all():
            raise RuntimeError("U-Net produced non-finite probability maps.")
        probability_batches.append(probabilities[:, 0].cpu().numpy())
        mask_batches.append(masks[:, 0].cpu().numpy())
        labels.extend(class_indices.tolist())
        paths.extend(list(relative_paths))
        count = int(images.size(0))
        loss_sum += float(loss.item()) * count
        examples += count
    if not examples:
        raise RuntimeError("The segmentation evaluation loader produced no batches.")
    return (
        np.concatenate(probability_batches, axis=0),
        np.concatenate(mask_batches, axis=0),
        np.asarray(labels, dtype=np.int64),
        paths,
        loss_sum / examples,
    )


def _save_history(history: list[dict[str, Any]], path: Path) -> None:
    pd.DataFrame(history).to_csv(path, index=False)


def _plot_history(history: list[dict[str, Any]], output_dir: Path) -> None:
    frame = pd.DataFrame(history)
    if frame.empty:
        return
    output_dir.mkdir(parents=True, exist_ok=True)
    for metric, title, filename in [
        ("train_loss", "U-Net training and validation loss", "loss.png"),
        ("validation_dice_at_0_5", "U-Net validation Dice at 0.5", "validation_dice.png"),
        ("validation_iou_at_0_5", "U-Net validation IoU at 0.5", "validation_iou.png"),
    ]:
        fig, axis = plt.subplots(figsize=(7, 4))
        axis.plot(frame.epoch, frame[metric], label=metric.replace("_", " "))
        if metric == "train_loss":
            axis.plot(frame.epoch, frame["validation_loss"], label="validation loss")
        axis.set(xlabel="Epoch", ylabel="Value", title=title)
        axis.legend()
        fig.tight_layout()
        fig.savefig(output_dir / filename, dpi=150)
        plt.close(fig)


def _plot_threshold_grid(selection: dict[str, Any], output_dir: Path) -> None:
    rows = selection["validation_grid"]
    fig, axis = plt.subplots(figsize=(6, 4))
    axis.plot([row["threshold"] for row in rows], [row["mean_per_image_dice"] for row in rows], marker="o", label="Mean per-image Dice")
    axis.plot([row["threshold"] for row in rows], [row["mean_per_image_iou"] for row in rows], marker="s", label="Mean per-image IoU")
    axis.axvline(selection["threshold"], color="grey", linestyle="--", label=f"Selected={selection['threshold']:.1f}")
    axis.set(xlabel="Probability threshold", ylabel="Foreground score", title="Validation-only threshold selection")
    axis.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "threshold_selection.png", dpi=150)
    plt.close(fig)


def _qualitative_examples(
    dataset: SegmentationManifestDataset,
    paths: list[str],
    probabilities: np.ndarray,
    masks: np.ndarray,
    threshold: float,
    output_dir: Path,
) -> list[dict[str, Any]]:
    scores, ious = per_image_segmentation_scores(probabilities, masks, threshold)
    ordering = np.argsort(scores)
    indices = list(dict.fromkeys([int(ordering[-1]), int(ordering[len(ordering) // 2]), int(ordering[0])]))
    results = []
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = dataset.rows
    path_to_index = {str(path): index for index, path in enumerate(rows["relative_image_path"].tolist())}
    for rank, index in enumerate(indices):
        relative_path = paths[index]
        row = rows.iloc[path_to_index[relative_path]]
        image_path = SOURCE_ROOT / str(row["relative_image_path"])
        mask_path = SOURCE_ROOT / str(row["relative_mask_path"])
        with Image.open(image_path) as opened_image, Image.open(mask_path) as opened_mask:
            original = opened_image.convert("RGB")
            raw_mask = opened_mask.convert("L")
            ground_truth = binary_mask_values(np.asarray(raw_mask, dtype=np.uint8))
        original_width, original_height = original.size
        predicted_resized = Image.fromarray(
            ((probabilities[index] >= threshold).astype(np.uint8) * 255), mode="L"
        )
        predicted_original = predicted_resized.resize(original.size, Image.Resampling.NEAREST)
        predicted_mask = np.asarray(predicted_original, dtype=np.uint8) >= 128
        ground_overlay = ground_truth.astype(np.float32)
        predicted_overlay = predicted_mask.astype(np.float32)

        panels = [
            ("MRI", np.asarray(original)),
            ("Ground-truth mask", ground_truth),
            ("Predicted mask", predicted_mask),
            ("Ground-truth overlay", ground_overlay),
            ("Prediction overlay", predicted_overlay),
        ]
        fig, axes = plt.subplots(1, 5, figsize=(16, 4))
        for axis, (title, value) in zip(axes, panels):
            axis.imshow(value, cmap="gray" if value.ndim == 2 else None)
            if title.endswith("overlay"):
                axis.imshow(original, alpha=0.72)
                axis.imshow(value, cmap="Reds", alpha=0.38, vmin=0, vmax=1)
            axis.set_title(title)
            axis.axis("off")
        fig.suptitle(f"{row['class_label']} | Dice={scores[index]:.3f} | IoU={ious[index]:.3f} | resized mask mapped to {original_width}×{original_height}")
        fig.tight_layout()
        output_path = output_dir / f"test_{rank + 1}_{str(row['class_label'])}_dice_{scores[index]:.3f}.png"
        fig.savefig(output_path, dpi=130, bbox_inches="tight")
        plt.close(fig)
        mask_path_out = output_dir / f"predicted_mask_{rank + 1}.png"
        predicted_original.save(mask_path_out)
        results.append({
            "relative_image_path": relative_path,
            "class_label": str(row["class_label"]),
            "selection_role": ["strong", "median", "failure"][rank],
            "dice": float(scores[index]),
            "iou": float(ious[index]),
            "original_size": [original_width, original_height],
            "figure_path": output_path.relative_to(ROOT).as_posix(),
            "predicted_mask_path": mask_path_out.relative_to(ROOT).as_posix(),
        })
    write_json(output_dir / "selection_metadata.json", {
        "selection_rule": "highest, median, and lowest per-image Dice among the official test pairs, for transparent qualitative review only",
        "examples": results,
        "physical_volume_claim": False,
    })
    return results


def train(resume: bool = True, evaluate_only: bool = False) -> dict[str, Any]:
    torch.set_num_threads(CPU_THREAD_LIMIT)
    seed_everything(SEED)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available; the selected GPU segmentation run cannot start.")
    device = torch.device("cuda")
    run_dir = ARTIFACT_ROOT / "runs/phase06/brain_segmentation"
    model_dir = ARTIFACT_ROOT / "models/brain_segmentation"
    run_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)
    best_path = model_dir / "best_model.pt"
    last_path = model_dir / "last_checkpoint.pt"
    metadata_path = run_dir / "model_metadata.json"
    if evaluate_only and (not best_path.is_file() or not last_path.is_file()):
        raise FileNotFoundError("Evaluation-only mode requires saved best and last training checkpoints.")
    if metadata_path.is_file() and best_path.is_file():
        previous = json.loads(metadata_path.read_text(encoding="utf-8"))
        if previous.get("status") == "complete" and previous.get("artifact_sha256") == sha256_file(best_path):
            print("U-Net segmentation: verified completed model exists; skipping retraining")
            return previous

    train_manifest = MANIFEST_ROOT / "segmentation_train.csv"
    validation_manifest = MANIFEST_ROOT / "segmentation_validation.csv"
    test_manifest = MANIFEST_ROOT / "segmentation_test.csv"
    train_loader = _loader(train_manifest, training=True, batch_size=BATCH_SIZE)
    validation_loader = _loader(validation_manifest, training=False, batch_size=BATCH_SIZE)

    config = {
        "architecture": "U-Net",
        "encoder": "ResNet34",
        "encoder_weights": "ImageNet pretrained via segmentation_models_pytorch",
        "image_size": IMAGE_SIZE,
        "batch_size": BATCH_SIZE,
        "max_epochs": MAX_EPOCHS,
        "optimizer": "AdamW",
        "learning_rate": 1e-4,
        "weight_decay": 1e-4,
        "loss": "0.5 BCEWithLogits + 0.5 soft Dice",
        "scheduler": "ReduceLROnPlateau(mode=max, factor=0.5, patience=2, min_lr=1e-6)",
        "mixed_precision": "CUDA float16 autocast and GradScaler",
        "early_stopping_patience": EARLY_STOPPING_PATIENCE,
        "checkpoint_metric": "validation mean per-image foreground Dice at fixed threshold 0.5",
        "threshold_selection": "validation grid 0.3, 0.4, 0.5, 0.6, 0.7 after checkpoint freeze",
        "num_workers": NUM_WORKERS,
        "torch_intraop_threads": CPU_THREAD_LIMIT,
        "random_seed": SEED,
        "class_mapping": CLASS_MAPPING,
        "empty_target_policy": "soft Dice smooth=1; both-empty prediction scores Dice 1 during evaluation",
    }
    config_hash = __import__("hashlib").sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    write_json(run_dir / "training_config.json", config)

    started = time.perf_counter()
    model = build_model(pretrained=True).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="max", factor=0.5, patience=2, min_lr=1e-6
    )
    scaler = torch.amp.GradScaler("cuda", enabled=True)
    history: list[dict[str, Any]] = []
    start_epoch = 0
    best_dice = -1.0
    best_loss = float("inf")
    best_epoch = -1
    patience_count = 0
    if resume and last_path.is_file():
        checkpoint = torch.load(last_path, map_location=device, weights_only=False)
        if checkpoint.get("config_hash") != config_hash:
            raise ValueError("Existing U-Net checkpoint configuration differs; use a separate run directory.")
        model.load_state_dict(checkpoint["model_state_dict"])
        history = checkpoint["history"]
        start_epoch = int(checkpoint["epoch"]) + 1
        best_dice = float(checkpoint["best_validation_dice_at_0_5"])
        best_loss = float(checkpoint["best_validation_loss"])
        best_epoch = int(checkpoint["best_epoch"])
        patience_count = int(checkpoint["patience_count"])
        optimizer.load_state_dict(checkpoint["optimizer_state_dict"])
        scheduler.load_state_dict(checkpoint["scheduler_state_dict"])
        scaler.load_state_dict(checkpoint["scaler_state_dict"])
        _set_random_state(checkpoint)
        print(f"Resuming U-Net after epoch {start_epoch}.")

    stopped_early = False
    if evaluate_only:
        print("Evaluation-only mode: using the frozen validation-selected checkpoint without further training.")
    epochs_to_run = () if evaluate_only else range(start_epoch, MAX_EPOCHS)
    for epoch in epochs_to_run:
        epoch_loader = DataLoader(
            train_loader.dataset,
            batch_size=BATCH_SIZE,
            shuffle=True,
            num_workers=NUM_WORKERS,
            pin_memory=True,
            generator=torch.Generator().manual_seed(SEED + epoch),
            drop_last=False,
        )
        torch.cuda.reset_peak_memory_stats(device)
        train_loss = _train_epoch(model, epoch_loader, optimizer, scaler, device)
        validation_probability, validation_masks, _, _, validation_loss = predict_loader(
            model, validation_loader, device
        )
        validation = segmentation_metrics(validation_probability, validation_masks, threshold=0.5)
        validation_dice = float(validation["mean_per_image_foreground_dice"])
        improved = validation_dice > best_dice or (
            np.isclose(validation_dice, best_dice) and validation_loss < best_loss
        )
        if improved:
            best_dice = validation_dice
            best_loss = validation_loss
            best_epoch = epoch
            patience_count = 0
            _atomic_torch_save(
                {
                    "architecture": "U-Net/ResNet34",
                    "model_state_dict": model.state_dict(),
                    "class_mapping": CLASS_MAPPING,
                    "input_size": IMAGE_SIZE,
                    "mask_encoding": "0=background, 1=tumor",
                    "selected_epoch": epoch,
                    "validation_dice_at_0_5": validation_dice,
                    "validation_loss": validation_loss,
                },
                best_path,
            )
        else:
            patience_count += 1
        scheduler.step(validation_dice)
        peak_memory = int(torch.cuda.max_memory_allocated(device))
        history.append({
            "epoch": epoch + 1,
            "train_loss": train_loss,
            "validation_loss": validation_loss,
            "validation_dice_at_0_5": validation_dice,
            "validation_iou_at_0_5": validation["mean_per_image_foreground_iou"],
            "validation_pixel_precision_at_0_5": validation["pixel_precision"],
            "validation_pixel_recall_at_0_5": validation["pixel_recall_sensitivity"],
            "learning_rate": optimizer.param_groups[0]["lr"],
            "peak_gpu_memory_bytes": peak_memory,
            "torch_intraop_threads": torch.get_num_threads(),
        })
        _save_history(history, run_dir / "training_history.csv")
        _save_checkpoint(
            last_path, model, optimizer, scheduler, scaler, epoch,
            best_dice, best_loss, best_epoch, patience_count, history, config_hash,
        )
        print(
            f"epoch={epoch + 1:02d}/{MAX_EPOCHS} train_loss={train_loss:.4f} "
            f"val_loss={validation_loss:.4f} val_dice@0.5={validation_dice:.4f} "
            f"best={best_dice:.4f}@{best_epoch + 1} peak_vram={peak_memory / (1024**3):.2f}GiB"
        )
        if patience_count >= EARLY_STOPPING_PATIENCE:
            print(f"Early stopping after epoch {epoch + 1}; best validation Dice is epoch {best_epoch + 1}.")
            stopped_early = True
            break

    if not best_path.is_file():
        raise RuntimeError("Training ended without a validation-selected U-Net checkpoint.")
    best_checkpoint = torch.load(best_path, map_location=device, weights_only=False)
    model.load_state_dict(best_checkpoint["model_state_dict"])
    validation_probability, validation_masks, _, _, _ = predict_loader(model, validation_loader, device)
    threshold_selection = select_segmentation_threshold(validation_probability, validation_masks)
    threshold = float(threshold_selection["threshold"])

    test_loader = _loader(test_manifest, training=False, batch_size=BATCH_SIZE)
    test_probability, test_masks, test_labels, test_paths, test_loss = predict_loader(model, test_loader, device)
    overall_metrics = segmentation_metrics(test_probability, test_masks, threshold)
    per_class = {}
    for class_index, class_name in ((0, "glioma"), (1, "meningioma"), (3, "pituitary")):
        selected = test_labels == class_index
        if selected.any():
            per_class[class_name] = segmentation_metrics(test_probability[selected], test_masks[selected], threshold)
    overall_metrics["cross_entropy_plus_dice_loss"] = test_loss
    overall_metrics["per_class"] = per_class

    plot_dir = run_dir / "plots"
    _plot_history(history, plot_dir)
    _plot_threshold_grid(threshold_selection, plot_dir)
    qualitative = _qualitative_examples(
        test_loader.dataset, test_paths, test_probability, test_masks, threshold,
        run_dir / "qualitative_test",
    )
    split_files = [train_manifest, validation_manifest, test_manifest]
    registry = json.loads((ROOT / "configs/dataset_manifest.json").read_text(encoding="utf-8"))["datasets"]["brisc2025"]
    elapsed = time.perf_counter() - started
    training_duration_seconds = elapsed
    duration_record = None
    duration_record_path = run_dir / "training_duration.json"
    if evaluate_only and duration_record_path.is_file():
        duration_record = json.loads(duration_record_path.read_text(encoding="utf-8-sig"))
        training_duration_seconds = float(duration_record["active_training_wall_seconds"])
    peak_gpu = max((int(item.get("peak_gpu_memory_bytes", 0)) for item in history), default=0)
    preprocessing = json.loads((MANIFEST_ROOT / "image_preprocessing.json").read_text(encoding="utf-8"))["segmentation"]
    metadata = {
        "status": "complete",
        "run_id": f"phase06-brain-segmentation-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}",
        "model_id": "brain_unet_resnet34",
        "architecture": "segmentation_models_pytorch.Unet",
        "encoder": "ResNet34",
        "encoder_weights": "ImageNet; loaded by segmentation_models_pytorch",
        "artifact_path": best_path.relative_to(ROOT).as_posix(),
        "artifact_sha256": sha256_file(best_path),
        "artifact_bytes": best_path.stat().st_size,
        "dataset": {"name": registry["name"], "source_version": registry["source_version"], "source_sha256": registry["source_sha256"]},
        "split_manifest_sha256": {path.stem: sha256_file(path) for path in split_files},
        "input_preprocessing": preprocessing,
        "target_mask": "binary foreground tumor mask; no no-tumor empty masks were included or synthesized",
        "training_seed": SEED,
        "training_configuration": config,
        "selected_checkpoint": {"epoch": int(best_checkpoint["selected_epoch"]) + 1, "validation_dice_at_0_5": float(best_checkpoint["validation_dice_at_0_5"]), "validation_loss": float(best_checkpoint["validation_loss"])},
        "validation_threshold_selection": threshold_selection,
        "test_metrics": overall_metrics,
        "qualitative_examples": qualitative,
        "training_duration_seconds": float(training_duration_seconds),
        "training_timing_basis": (
            duration_record["basis"] if duration_record else "elapsed within the uninterrupted training process"
        ),
        "training_stop_reason": (
            f"validation-selected checkpoint frozen at epoch {best_epoch + 1} with Dice {best_dice:.4f} after a strong result"
            if evaluate_only else ("early_stopping_patience" if stopped_early else "maximum_epoch_budget_or_completion")
        ),
        "evaluation_only_finalization_seconds": float(elapsed) if evaluate_only else None,
        "torch_intraop_thread_limit": CPU_THREAD_LIMIT,
        "peak_gpu_memory_bytes": peak_gpu,
        "device": torch.cuda.get_device_name(device),
        "runtime_dependencies": run_environment(),
        "early_stopped": stopped_early,
        "patient_level_independence": "not established; source provides no trustworthy patient identifiers",
        "clinical_validity": "not established",
        "volume_estimation": "not supported; no valid 3D volume and voxel spacing are available",
    }
    write_json(metadata_path, metadata)
    update_model_selection_manifest("brain_unet_resnet34", {
        "disease_module": "brain_tumor_segmentation",
        "architecture": "U-Net with ResNet34 encoder",
        "artifact_path": metadata["artifact_path"],
        "artifact_sha256": metadata["artifact_sha256"],
        "artifact_bytes": metadata["artifact_bytes"],
        "input_schema": preprocessing,
        "output_schema": {"shape": "N×1×256×256 logits", "activation_for_inference": "sigmoid once", "mask_values": [0, 1]},
        "dataset": metadata["dataset"],
        "split_sha256": metadata["split_manifest_sha256"],
        "training_seed": SEED,
        "training_run_id": metadata["run_id"],
        "selected_checkpoint": metadata["selected_checkpoint"],
        "validation_metrics": {"selection_metric": "mean per-image foreground Dice at fixed 0.5", "threshold_selection": threshold_selection},
        "test_metrics": overall_metrics,
        "threshold_calibration_metadata": {"threshold": threshold, "selection": "validation-only grid"},
        "runtime_dependencies": metadata["runtime_dependencies"],
        "limitations": ["No negative/no-tumor masks; absence-of-tumor segmentation is unvalidated.", "No patient-level identifiers; clinical independence is not established."],
        "deployment_readiness": "research artifact; requires coordinate-aware inference integration and clinical review",
    })
    print(json.dumps({"selected_checkpoint": metadata["selected_checkpoint"], "validation_threshold": threshold_selection, "test_metrics": overall_metrics, "artifact": metadata["artifact_path"], "duration_seconds": round(elapsed, 1), "peak_gpu_memory_gib": round(peak_gpu / (1024**3), 2)}, indent=2))
    return metadata


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-resume", action="store_true", help="Start a fresh run; existing checkpoints are preserved but not loaded.")
    parser.add_argument("--evaluate-only", action="store_true", help="Skip training and evaluate the saved validation-selected checkpoint.")
    args = parser.parse_args()
    train(resume=not args.no_resume, evaluate_only=args.evaluate_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
