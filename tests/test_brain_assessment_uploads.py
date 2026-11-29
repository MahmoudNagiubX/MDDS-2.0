from io import BytesIO

import pytest
from PIL import Image

from app.services.prediction.brain_assessment_service import BrainAssessmentService, decode_mri_image


def _image_bytes(image_format="PNG", size=(160, 120)):
    output = BytesIO()
    Image.new("RGB", size, (30, 60, 90)).save(output, format=image_format)
    return output.getvalue()


def test_brain_upload_decodes_supported_content_and_normalizes_to_rgb_png():
    image = decode_mri_image(_image_bytes("JPEG"))
    assert image.mode == "RGB"
    assert image.size == (160, 120)


def test_brain_upload_rejects_unsupported_content_and_corrupt_bytes():
    with pytest.raises(ValueError, match="Only PNG"):
        decode_mri_image(_image_bytes("GIF"))
    with pytest.raises(ValueError, match="valid MRI image"):
        decode_mri_image(b"not an image")


def test_brain_upload_rejects_tiny_dimensions_and_oversized_payload():
    with pytest.raises(ValueError, match="dimensions"):
        decode_mri_image(_image_bytes("PNG", (16, 16)))
    with pytest.raises(ValueError, match="7 MB"):
        decode_mri_image(b"x" * (7 * 1024 * 1024 + 1))


def test_no_tumor_class_never_runs_segmentation():
    assert BrainAssessmentService.should_generate_segmentation("glioma") is True
    assert BrainAssessmentService.should_generate_segmentation("no_tumor") is False
