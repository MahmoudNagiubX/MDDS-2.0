"""Private, single-upload EfficientNet, Grad-CAM, and U-Net assessment flow."""

from __future__ import annotations

from io import BytesIO
import math
from typing import Any

import numpy as np
from PIL import Image, ImageOps

from app.core.managers.selected_model_manager import EXPECTED_CLASS_MAPPING, selected_model_manager


CLASSIFIER_SIZE = 260
SEGMENTATION_SIZE = 256
MAX_IMAGE_PIXELS = 25_000_000
MAX_UPLOAD_BYTES = 7 * 1024 * 1024
ALLOWED_FORMATS = {"PNG", "JPEG", "BMP"}
CLASS_NAMES = [EXPECTED_CLASS_MAPPING[str(index)] for index in range(4)]
IMAGE_MEAN = (0.485, 0.456, 0.406)
IMAGE_STD = (0.229, 0.224, 0.225)
NO_TUMOR = "no_tumor"
UNSUPPORTED_MRI_SLICE_MESSAGE = "This file does not appear to be a supported 2D brain MRI slice."
_GUARD_MAX_ASPECT_RATIO = 2.4
_GUARD_MAX_ANALYSIS_SIDE = 512
_GUARD_GRID_SIZE = 128


class MRIInputError(ValueError):
    """A pre-inference rejection with a patient-safe input state."""

    def __init__(self, message: str, state: str = "unsupported") -> None:
        super().__init__(message)
        self.state = state


def _reject_unsupported_mri(state: str = "unsupported") -> None:
    if state == "poor_quality":
        raise MRIInputError("The image quality is not sufficient for a reliable review.", state)
    raise MRIInputError(UNSUPPORTED_MRI_SLICE_MESSAGE, state)


def _validate_mri_slice(image: Image.Image) -> None:
    """Conservatively reject colorful, UI/poster, blank, and non-MRI visuals before inference."""
    width, height = image.size
    if max(width / height, height / width) > _GUARD_MAX_ASPECT_RATIO:
        _reject_unsupported_mri()

    work = image
    if max(width, height) > _GUARD_MAX_ANALYSIS_SIDE:
        work = image.copy()
        # Nearest-neighbor preserves discrete UI color accents and flat palette counts on large captures.
        work.thumbnail((_GUARD_MAX_ANALYSIS_SIDE, _GUARD_MAX_ANALYSIS_SIDE), Image.Resampling.NEAREST)

    rgb = np.asarray(work, dtype=np.int16)
    channel_spread = rgb.max(axis=2) - rgb.min(axis=2)
    if (
        float(channel_spread.mean()) > 10.0
        or float((channel_spread > 20).mean()) > 0.015
        or float((channel_spread > 40).mean()) > 0.004
    ):
        _reject_unsupported_mri()

    gray_image = work.convert("L")
    gray = np.asarray(gray_image, dtype=np.uint8)
    gray_height, gray_width = gray.shape
    p2, p98 = np.percentile(gray, (2, 98))
    if float(gray.std()) < 12.0 or float(p98 - p2) < 40.0:
        _reject_unsupported_mri("poor_quality")

    if (
        float(gray.mean()) > 155.0
        or float(np.median(gray)) > 180.0
        or float((gray >= 230).mean()) > 0.25
        or float((gray <= 65).mean()) < 0.08
    ):
        _reject_unsupported_mri()

    grid = np.asarray(gray_image.resize((_GUARD_GRID_SIZE, _GUARD_GRID_SIZE), Image.Resampling.BILINEAR), dtype=np.float32)
    outer_mask = np.ones((_GUARD_GRID_SIZE, _GUARD_GRID_SIZE), dtype=bool)
    outer_mask[16:112, 16:112] = False
    center = grid[32:96, 32:96]
    if float(np.percentile(grid[outer_mask], 25)) > 65.0:
        _reject_unsupported_mri()
    if float(center.std()) < 4.0:
        _reject_unsupported_mri("poor_quality")

    # Keep small images at native scale so interpolation does not flatten genuine tissue gradients.
    nf_width, nf_height = min(gray_width, _GUARD_GRID_SIZE), min(gray_height, _GUARD_GRID_SIZE)
    nf_grid = gray if (nf_width, nf_height) == (gray_width, gray_height) else np.asarray(
        gray_image.resize((nf_width, nf_height), Image.Resampling.BILINEAR),
        dtype=np.float32,
    )
    nf_center = nf_grid[nf_height // 4 : (3 * nf_height) // 4, nf_width // 4 : (3 * nf_width) // 4].astype(np.float32)
    nonflat = 1.0 - 0.5 * (
        float((np.abs(np.diff(nf_center, axis=1)) <= 1.0).mean())
        + float((np.abs(np.diff(nf_center, axis=0)) <= 1.0).mean())
    )
    if nonflat < 0.27:
        _reject_unsupported_mri()

    interior = gray[gray_height // 4 : (3 * gray_height) // 4, gray_width // 4 : (3 * gray_width) // 4]
    counts = np.bincount(interior.ravel(), minlength=256)
    active_bins = int((counts > interior.size * 0.001).sum())
    top3_fraction = float(np.sort(counts)[-3:].sum() / interior.size)
    if active_bins < 25 or top3_fraction > 0.55:
        _reject_unsupported_mri()

    gx = np.abs(grid[:, 1:] - grid[:, :-1])[:-1, :]
    gy = np.abs(grid[1:, :] - grid[:-1, :])[:, :-1]
    gd1 = np.abs(grid[1:, 1:] - grid[:-1, :-1]) / math.sqrt(2.0)
    gd2 = np.abs(grid[1:, :-1] - grid[:-1, 1:]) / math.sqrt(2.0)
    diag_mean = float((gd1 + gd2).mean())
    if diag_mean <= 1e-6:
        _reject_unsupported_mri()
    hv_ratio = float((gx + gy).mean()) / diag_mean
    if hv_ratio < 0.87 or hv_ratio > 1.20:
        _reject_unsupported_mri()

    gray_f = gray.astype(np.float32)
    neighbor_grad = 0.5 * (
        float(np.abs(np.diff(gray_f, axis=1)).mean())
        + float(np.abs(np.diff(gray_f, axis=0)).mean())
    )
    if neighbor_grad > 38.0:
        _reject_unsupported_mri()


def decode_mri_image(image_bytes: bytes) -> Image.Image:
    """Decode content, enforce a conservative pixel limit, and drop metadata."""
    if not image_bytes or len(image_bytes) > MAX_UPLOAD_BYTES:
        raise MRIInputError("MRI image must be non-empty and no larger than 7 MB.", "poor_quality")
    try:
        with Image.open(BytesIO(image_bytes)) as opened:
            if opened.format not in ALLOWED_FORMATS:
                raise MRIInputError("Only PNG, JPEG, and BMP MRI images are supported.", "unsupported")
            if opened.width < 32 or opened.height < 32:
                raise MRIInputError("MRI image dimensions are too small for a reliable review.", "poor_quality")
            if opened.width * opened.height > MAX_IMAGE_PIXELS:
                raise MRIInputError("MRI image dimensions exceed the supported image limit.", "poor_quality")
            opened.verify()
        with Image.open(BytesIO(image_bytes)) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise MRIInputError("The uploaded image exceeds the supported image dimensions.", "poor_quality") from error
    except (OSError, SyntaxError) as error:
        raise MRIInputError("The uploaded image is damaged or unreadable.", "poor_quality") from error
    if image.width * image.height > MAX_IMAGE_PIXELS:
        raise MRIInputError("MRI image dimensions are outside the supported range.", "poor_quality")
    _validate_mri_slice(image)
    return image


def _png_bytes(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _overlay(image: Image.Image, mask: np.ndarray, color: tuple[int, int, int], alpha: float) -> Image.Image:
    layer = Image.new("RGB", image.size, color)
    mask_image = Image.fromarray(np.asarray(mask, dtype=np.uint8)).resize(image.size, Image.Resampling.BILINEAR)
    return Image.composite(layer, image, mask_image.point(lambda value: int(value * alpha)))


class BrainAssessmentService:
    def __init__(self, manager=selected_model_manager) -> None:
        self.models = manager

    @staticmethod
    def should_generate_segmentation(predicted_class: str) -> bool:
        """Only show a lesion-region research mask for a predicted tumor class."""
        return predicted_class in {"glioma", "meningioma", "pituitary"}

    @staticmethod
    def _tensor(image: Image.Image, size: int):
        import torch
        from torchvision.transforms import InterpolationMode, Normalize, Resize, ToTensor

        transformed = Resize((size, size), interpolation=InterpolationMode.BILINEAR)(image)
        tensor = Normalize(IMAGE_MEAN, IMAGE_STD)(ToTensor()(transformed))
        return tensor.unsqueeze(0), torch

    @staticmethod
    def _gradcam(model, tensor, device, class_index: int) -> np.ndarray:
        import torch
        import torch.nn.functional as functional

        activations: list[torch.Tensor] = []

        def capture(_module, _inputs, output):
            output.retain_grad()
            activations.append(output)

        target_layer = model.features[-1]
        handle = target_layer.register_forward_hook(capture)
        try:
            model.zero_grad(set_to_none=True)
            logits = model(tensor.to(device))
            logits[0, class_index].backward()
            activation = activations[-1]
            gradient = activation.grad
            if gradient is None:
                raise RuntimeError("Grad-CAM gradients were unavailable.")
            weights = gradient.mean(dim=(2, 3), keepdim=True)
            heat = torch.relu((weights * activation).sum(dim=1, keepdim=True))
            heat = functional.interpolate(heat, size=(CLASSIFIER_SIZE, CLASSIFIER_SIZE), mode="bilinear", align_corners=False)
            values = heat[0, 0].detach().float().cpu().numpy()
            maximum = float(values.max())
            if not math.isfinite(maximum):
                raise RuntimeError("Grad-CAM returned non-finite values.")
            if maximum > 0:
                values /= maximum
            return np.clip(values, 0.0, 1.0)
        finally:
            handle.remove()
            model.zero_grad(set_to_none=True)

    def analyze(self, image_bytes: bytes) -> dict[str, Any]:
        image = decode_mri_image(image_bytes)
        segmentation_metadata = self.models.model_metadata("brain_unet_resnet34")
        segmentation_threshold = float(segmentation_metadata["threshold_calibration_metadata"]["threshold"])
        if not 0.0 < segmentation_threshold < 1.0:
            raise RuntimeError("The segmentation threshold in the selected model manifest is invalid.")
        classifier, device, classifier_meta = self.models.get_torch_model("brain_efficientnet_b2")
        calibration = classifier_meta.get("inference_calibration")
        calibration = calibration if isinstance(calibration, dict) else {}
        temperature = calibration.get("temperature")
        acceptance_threshold = calibration.get("selective_acceptance_threshold")
        calibration_ready = (
            isinstance(temperature, (int, float))
            and not isinstance(temperature, bool)
            and math.isfinite(float(temperature))
            and float(temperature) > 0
            and isinstance(acceptance_threshold, (int, float))
            and not isinstance(acceptance_threshold, bool)
            and math.isfinite(float(acceptance_threshold))
            and 0 < float(acceptance_threshold) <= 1
            and calibration.get("fitted_on") == "validation"
        )
        temperature_value = float(temperature) if calibration_ready else 1.0
        classifier_tensor, torch = self._tensor(image, CLASSIFIER_SIZE)
        with torch.inference_mode():
            logits = classifier(classifier_tensor.to(device))
            probabilities = torch.softmax(logits.float() / temperature_value, dim=1)[0].cpu().numpy()
        if probabilities.shape != (4,) or not np.isfinite(probabilities).all():
            raise RuntimeError("The brain classifier returned invalid class scores.")
        class_index = int(np.argmax(probabilities))
        predicted_class = CLASS_NAMES[class_index]
        scores = {CLASS_NAMES[index]: float(probabilities[index]) for index in range(4)}
        predicted_score = scores[predicted_class]
        reliability_state = "uncertain"
        reliability_reason = "calibration_metadata_unavailable"
        if calibration_ready:
            if predicted_score < float(acceptance_threshold):
                reliability_state = "uncertain"
                reliability_reason = "below_validated_selective_threshold"
            elif predicted_class == NO_TUMOR:
                reliability_state = "no_pattern_detected"
                reliability_reason = "accepted_no_tumor_model_category"
        assets: dict[str, bytes] = {"original": _png_bytes(image)}
        explanation: dict[str, Any] = {"status": "unavailable", "kind": "Grad-CAM", "meaning": "Regions influencing the classification model; not a tumor boundary."}
        partial_errors: list[str] = []
        try:
            heat = self._gradcam(classifier, classifier_tensor, device, class_index)
            heat_image = Image.fromarray(np.uint8(heat * 255), mode="L").resize(image.size, Image.Resampling.BILINEAR)
            heat_array = np.asarray(heat_image, dtype=np.uint8)
            color = np.zeros((heat_array.shape[0], heat_array.shape[1], 3), dtype=np.uint8)
            color[:, :, 0] = heat_array
            color[:, :, 1] = np.maximum(0, 255 - np.abs(heat_array.astype(np.int16) - 170).astype(np.uint8))
            color[:, :, 2] = np.maximum(0, 180 - heat_array // 2)
            heat_rgb = Image.fromarray(color, mode="RGB")
            overlay = Image.blend(image, heat_rgb, 0.35)
            assets["gradcam"] = _png_bytes(heat_rgb)
            assets["gradcam_overlay"] = _png_bytes(overlay)
            explanation = {"status": "available", "kind": "Grad-CAM", "target_class": predicted_class, "meaning": "Regions influencing the classification model; not a tumor boundary, causal explanation, or confirmed lesion location."}
        except Exception as error:
            partial_errors.append(f"Grad-CAM unavailable ({type(error).__name__}).")

        segmentation: dict[str, Any] = {
            "status": "not_run_no_tumor_class" if predicted_class == NO_TUMOR else "unavailable",
            "display_policy": "Do not display a lesion overlay when the classifier predicts no_tumor; absence-of-tumor segmentation is unvalidated.",
            "threshold": segmentation_threshold,
        }
        if self.should_generate_segmentation(predicted_class):
            try:
                segmenter, segmentation_device, segmentation_meta = self.models.get_torch_model("brain_unet_resnet34")
                segmentation_tensor, _ = self._tensor(image, SEGMENTATION_SIZE)
                with torch.inference_mode():
                    logits = segmenter(segmentation_tensor.to(segmentation_device))
                    if tuple(logits.shape) != (1, 1, SEGMENTATION_SIZE, SEGMENTATION_SIZE):
                        raise RuntimeError("The segmenter returned an unexpected output shape.")
                    probability_map = torch.sigmoid(logits.float())[0, 0].cpu().numpy()
                if not np.isfinite(probability_map).all():
                    raise RuntimeError("The segmenter returned non-finite mask probabilities.")
                small_mask = (probability_map >= segmentation_threshold).astype(np.uint8)
                mask_image = Image.fromarray(small_mask * 255, mode="L").resize(image.size, Image.Resampling.NEAREST)
                full_mask = np.asarray(mask_image, dtype=np.uint8)
                pixels = int((full_mask >= 128).sum())
                if pixels > 0:
                    overlay_image = Image.blend(image, Image.new("RGB", image.size, (255, 40, 40)), 0.38)
                    overlay_image = Image.composite(overlay_image, image, mask_image)
                    assets["mask"] = _png_bytes(mask_image)
                    assets["segmentation_overlay"] = _png_bytes(overlay_image)
                    segmentation_status = "available"
                    segmentation_meaning = (
                        "Research visualization of a model-predicted region; not a ground-truth annotation or physical tumor measurement."
                    )
                else:
                    segmentation_status = "empty_mask"
                    segmentation_meaning = (
                        "The segmentation model ran, but no pixels exceeded the threshold; no region was highlighted."
                    )
                segmentation = {
                    "status": segmentation_status,
                    "threshold": segmentation_threshold,
                    "mask_dimensions": {"width": image.width, "height": image.height},
                    "mask_pixel_count": pixels,
                    "image_pixel_fraction": pixels / float(image.width * image.height),
                    "meaning": segmentation_meaning,
                    "model": {"id": "brain_unet_resnet34", "version": segmentation_meta["training_run_id"]},
                }
                if segmentation_status == "available" and calibration_ready and predicted_score >= float(acceptance_threshold):
                    reliability_state = "screening_finding"
                    reliability_reason = "selective_classifier_and_region_output_available"
                elif segmentation_status != "available":
                    reliability_state = "disagreement"
                    reliability_reason = "tumor_associated_class_without_highlighted_region"
            except Exception as error:
                partial_errors.append(f"Tumor-region visualization unavailable ({type(error).__name__}).")
                segmentation["status"] = "failed"
                reliability_state = "disagreement"
                reliability_reason = "tumor_associated_class_without_available_region_output"

        limitations = list(classifier_meta.get("limitations", []))
        limitations.extend([
            "The image classifier is intended for the BRISC-style 2D MRI image domain and is not validated for CT, photographs, screenshots, other MRI sequences, or other acquisition domains.",
            "Temperature scaling and selective abstention were evaluated on BRISC splits only; scores are not clinical probabilities, and patient-level independence or clinical validity is not established.",
            "The upload checks reject some obvious unsupported or poor-quality images but are not a validated detector for all MRI, CT, X-ray, photograph, or screenshot inputs.",
            "A no_tumor classification does not rule out disease. Segmentation absence performance is unvalidated because the held-out set had no confirmed negative masks.",
            "Grad-CAM highlights regions influencing the classifier and is not a precise tumor boundary.",
        ])
        return {
            "model": {"id": "brain_efficientnet_b2", "architecture": classifier_meta["architecture"], "version": classifier_meta["training_run_id"], "artifact_sha256": classifier_meta["artifact_sha256"]},
            "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="seconds"),
            "result": {
                "predicted_class": predicted_class,
                "classification": (
                    "abstain_uncertain" if reliability_state == "uncertain"
                    else "abstain_disagreement" if reliability_state == "disagreement"
                    else "pattern_suggestive" if predicted_class != NO_TUMOR
                    else "no_tumor_pattern_predicted"
                ),
                "model_score": predicted_score,
                "class_scores": scores,
                "calibrated": bool(calibration_ready),
                "reliability": {
                    "state": reliability_state,
                    "reason": reliability_reason,
                    "acceptance_threshold": float(acceptance_threshold) if calibration_ready else None,
                    "calibration_id": calibration.get("calibration_id") if calibration_ready else None,
                },
            },
            "explanation": explanation,
            "segmentation": segmentation,
            "image": {"width": image.width, "height": image.height, "format": "PNG"},
            "assets": assets,
            "status": "partial" if partial_errors else "complete",
            "partial_errors": partial_errors,
            "limitations": list(dict.fromkeys(limitations)),
            "next_steps": ["Have the MRI interpreted by a qualified radiologist; seek professional care for symptoms or concerns."],
        }


brain_assessment_service = BrainAssessmentService()
