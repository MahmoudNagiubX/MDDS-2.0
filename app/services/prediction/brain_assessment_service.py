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


def decode_mri_image(image_bytes: bytes) -> Image.Image:
    """Decode content, enforce a conservative pixel limit, and drop metadata."""
    if not image_bytes or len(image_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("MRI image must be non-empty and no larger than 7 MB.")
    try:
        with Image.open(BytesIO(image_bytes)) as opened:
            if opened.format not in ALLOWED_FORMATS:
                raise ValueError("Only PNG, JPEG, and BMP MRI images are supported.")
            if opened.width < 32 or opened.height < 32 or opened.width * opened.height > MAX_IMAGE_PIXELS:
                raise ValueError("MRI image dimensions are outside the supported range.")
            opened.verify()
        with Image.open(BytesIO(image_bytes)) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise ValueError("The uploaded image exceeds the supported image dimensions.") from error
    except (OSError, SyntaxError) as error:
        raise ValueError("The uploaded file is not a valid MRI image.") from error
    if image.width * image.height > MAX_IMAGE_PIXELS:
        raise ValueError("MRI image dimensions are outside the supported range.")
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
        classifier_tensor, torch = self._tensor(image, CLASSIFIER_SIZE)
        with torch.inference_mode():
            logits = classifier(classifier_tensor.to(device))
            probabilities = torch.softmax(logits.float(), dim=1)[0].cpu().numpy()
        if probabilities.shape != (4,) or not np.isfinite(probabilities).all():
            raise RuntimeError("The brain classifier returned invalid class scores.")
        class_index = int(np.argmax(probabilities))
        predicted_class = CLASS_NAMES[class_index]
        scores = {CLASS_NAMES[index]: float(probabilities[index]) for index in range(4)}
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
                overlay_image = Image.blend(image, Image.new("RGB", image.size, (255, 40, 40)), 0.38)
                overlay_image = Image.composite(overlay_image, image, mask_image)
                assets["mask"] = _png_bytes(mask_image)
                assets["segmentation_overlay"] = _png_bytes(overlay_image)
                pixels = int((full_mask >= 128).sum())
                segmentation = {
                    "status": "available",
                    "threshold": segmentation_threshold,
                    "mask_dimensions": {"width": image.width, "height": image.height},
                    "mask_pixel_count": pixels,
                    "image_pixel_fraction": pixels / float(image.width * image.height),
                    "meaning": "Research visualization of a model-predicted region; not a ground-truth annotation or physical tumor measurement.",
                    "model": {"id": "brain_unet_resnet34", "version": segmentation_meta["training_run_id"]},
                }
            except Exception as error:
                partial_errors.append(f"Tumor-region visualization unavailable ({type(error).__name__}).")
                segmentation["status"] = "failed"

        limitations = list(classifier_meta.get("limitations", []))
        limitations.extend([
            "The image classifier is intended for the BRISC-style 2D MRI image domain and is not validated for CT, photographs, screenshots, other MRI sequences, or other acquisition domains.",
            "Model scores are not calibrated diagnostic probabilities; no patient-level independence or clinical validity is established.",
            "A no_tumor classification does not rule out disease. Segmentation absence performance is unvalidated because the held-out set had no confirmed negative masks.",
            "Grad-CAM highlights regions influencing the classifier and is not a precise tumor boundary.",
        ])
        return {
            "model": {"id": "brain_efficientnet_b2", "architecture": classifier_meta["architecture"], "version": classifier_meta["training_run_id"], "artifact_sha256": classifier_meta["artifact_sha256"]},
            "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="seconds"),
            "result": {"predicted_class": predicted_class, "classification": "pattern_suggestive" if predicted_class != NO_TUMOR else "no_tumor_pattern_predicted", "model_score": scores[predicted_class], "class_scores": scores, "calibrated": False},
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
