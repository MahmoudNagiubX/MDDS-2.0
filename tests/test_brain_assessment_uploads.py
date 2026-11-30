from io import BytesIO
import re

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.services.prediction.brain_assessment_service import (
    UNSUPPORTED_MRI_SLICE_MESSAGE,
    BrainAssessmentService,
    decode_mri_image,
)


def _mri_like_image(size=(160, 120), mode="L"):
    width, height = size
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    nx = (xx - width / 2.0) / (width * 0.34)
    ny = (yy - height / 2.0) / (height * 0.40)
    radius = np.sqrt(nx**2 + ny**2)

    canvas = np.zeros((height, width), dtype=np.float32)
    skull = (radius >= 0.85) & (radius <= 0.98)
    canvas[skull] = 165.0 - 40.0 * np.abs(radius[skull] - 0.915) / 0.065

    brain = radius < 0.85
    parenchyma = (
        92.0
        + 24.0 * np.sin(nx * 9.0 + np.cos(ny * 7.0))
        + 16.0 * np.cos(ny * 11.0 - np.sin(nx * 6.0))
    )
    canvas[brain] = np.clip(parenchyma[brain], 42.0, 145.0)
    ventricles = ((np.abs(nx) - 0.12) ** 2 / 0.015 + (ny / 0.22) ** 2) < 1.0
    canvas[ventricles] = 26.0

    image = Image.fromarray(canvas.astype(np.uint8), mode="L")
    return image if mode == "L" else image.convert(mode)


def _image_bytes(image_format="PNG", size=(160, 120), mode="L"):
    output = BytesIO()
    _mri_like_image(size=size, mode=mode).save(output, format=image_format)
    return output.getvalue()


def _encode_bytes(image: Image.Image, image_format="PNG") -> bytes:
    output = BytesIO()
    image.save(output, format=image_format)
    return output.getvalue()


def _colorful_poster_bytes() -> bytes:
    poster = Image.new("RGB", (512, 512), (245, 240, 220))
    draw = ImageDraw.Draw(poster)
    draw.rectangle([0, 0, 512, 160], fill=(24, 92, 198))
    draw.ellipse([136, 190, 376, 430], fill=(224, 72, 52))
    draw.rectangle([72, 440, 440, 488], fill=(32, 152, 104))
    return _encode_bytes(poster, "PNG")


def _light_ui_with_accent_bytes() -> bytes:
    ui = Image.new("RGB", (640, 480), (248, 250, 252))
    draw = ImageDraw.Draw(ui)
    draw.rectangle([24, 24, 616, 84], fill=(255, 255, 255), outline=(210, 214, 220))
    draw.rectangle([24, 108, 616, 456], fill=(255, 255, 255), outline=(210, 214, 220))
    draw.rectangle([450, 38, 590, 70], fill=(15, 118, 110))
    for y in range(140, 400, 28):
        draw.rectangle([52, y, 420, y + 10], fill=(45, 55, 72))
    return _encode_bytes(ui, "PNG")


def _dark_monochrome_ui_bytes() -> bytes:
    ui = Image.new("RGB", (640, 480), (24, 24, 24))
    draw = ImageDraw.Draw(ui)
    draw.rectangle([16, 16, 624, 68], fill=(38, 38, 38), outline=(72, 72, 72))
    draw.rectangle([16, 84, 200, 464], fill=(32, 32, 32), outline=(68, 68, 68))
    draw.rectangle([216, 84, 624, 464], fill=(32, 32, 32), outline=(68, 68, 68))
    for y in range(112, 420, 26):
        draw.rectangle([240, y, 540, y + 10], fill=(185, 185, 185))
    return _encode_bytes(ui, "PNG")


def _monochrome_landscape_photo_bytes() -> bytes:
    yy, xx = np.mgrid[0:400, 0:512].astype(np.float32)
    sky_and_ground = np.where(
        yy < 180,
        225.0 - 0.15 * yy + 10.0 * np.sin(xx / 32.0),
        95.0 + 25.0 * np.sin(xx / 18.0) * np.cos(yy / 14.0),
    )
    image = Image.fromarray(np.clip(sky_and_ground, 0, 255).astype(np.uint8), mode="L")
    return _encode_bytes(image, "JPEG")


def _monochrome_random_noise_bytes() -> bytes:
    rng = np.random.default_rng(17)
    noise = rng.integers(0, 256, size=(256, 256), dtype=np.uint8)
    return _encode_bytes(Image.fromarray(noise, mode="L"), "PNG")


def test_brain_upload_decodes_supported_content_and_normalizes_to_rgb_png():
    image = decode_mri_image(_image_bytes("JPEG", size=(160, 120), mode="L"))
    assert image.mode == "RGB"
    assert image.size == (160, 120)

    mri_512 = _mri_like_image(size=(512, 512), mode="L")
    decoded_512 = decode_mri_image(_encode_bytes(mri_512, "PNG"))
    assert decoded_512.mode == "RGB"
    assert decoded_512.size == (512, 512)
    assert np.array_equal(np.asarray(decoded_512), np.asarray(mri_512.convert("RGB")))


def test_brain_upload_accepts_bmp_and_subtle_monochrome_tint():
    bmp_image = decode_mri_image(_image_bytes("BMP", size=(256, 256), mode="RGB"))
    assert bmp_image.mode == "RGB"
    assert bmp_image.size == (256, 256)

    tinted = np.asarray(_mri_like_image(size=(256, 256), mode="RGB"), dtype=np.int16)
    tinted[:, :, 0] = np.clip(tinted[:, :, 0] + 3, 0, 255)
    tinted[:, :, 2] = np.clip(tinted[:, :, 2] - 3, 0, 255)
    decoded = decode_mri_image(_encode_bytes(Image.fromarray(tinted.astype(np.uint8), mode="RGB"), "PNG"))
    assert decoded.mode == "RGB"
    assert decoded.size == (256, 256)


def test_brain_upload_rejects_unsupported_content_and_corrupt_bytes():
    with pytest.raises(ValueError, match="Only PNG"):
        output = BytesIO()
        _mri_like_image().save(output, format="GIF")
        decode_mri_image(output.getvalue())
    with pytest.raises(ValueError, match="valid MRI image"):
        decode_mri_image(b"not an image")


def test_brain_upload_rejects_tiny_dimensions_and_oversized_payload():
    with pytest.raises(ValueError, match="dimensions"):
        decode_mri_image(_image_bytes("PNG", (16, 16)))
    with pytest.raises(ValueError, match="7 MB"):
        decode_mri_image(b"x" * (7 * 1024 * 1024 + 1))


@pytest.mark.parametrize(
    "payload_factory",
    [
        _colorful_poster_bytes,
        _light_ui_with_accent_bytes,
        _dark_monochrome_ui_bytes,
        _monochrome_landscape_photo_bytes,
        _monochrome_random_noise_bytes,
        lambda: _encode_bytes(Image.new("L", (256, 256), 120), "PNG"),
        lambda: _encode_bytes(Image.new("RGB", (640, 200), (20, 20, 20)), "PNG"),
    ],
)
def test_brain_upload_rejects_non_mri_posters_ui_and_monochrome_visuals(payload_factory):
    with pytest.raises(ValueError, match=f"^{re.escape(UNSUPPORTED_MRI_SLICE_MESSAGE)}$"):
        decode_mri_image(payload_factory())


class _SpyModelManager:
    def __init__(self):
        self.calls = 0

    def model_metadata(self, _model_id):
        self.calls += 1
        raise AssertionError("model_metadata must not be called for rejected images")

    def get_torch_model(self, _model_id):
        self.calls += 1
        raise AssertionError("get_torch_model must not be called for rejected images")


def test_rejected_non_mri_image_never_accesses_or_loads_models():
    spy_manager = _SpyModelManager()
    service = BrainAssessmentService(manager=spy_manager)

    for rejected_bytes in (_colorful_poster_bytes(), _dark_monochrome_ui_bytes(), _monochrome_landscape_photo_bytes()):
        with pytest.raises(ValueError, match=f"^{re.escape(UNSUPPORTED_MRI_SLICE_MESSAGE)}$"):
            service.analyze(rejected_bytes)

    assert spy_manager.calls == 0


def test_brain_upload_route_returns_415_unsupported_upload_without_loading_models(client, monkeypatch):
    from app.api import routes as api_routes

    spy_manager = _SpyModelManager()
    monkeypatch.setattr(api_routes.brain_assessment_service, "models", spy_manager)

    register = client.post("/api/auth/register", json={
        "username": "mri-guard-user",
        "email": "mri-guard@example.test",
        "password": "safe-test-password",
    })
    assert register.status_code == 201
    login = client.post("/api/auth/login", json={
        "identifier": "mri-guard@example.test",
        "password": "safe-test-password",
    })
    assert login.status_code == 200

    response = client.post(
        "/api/assessments/brain",
        data={"mri_image": (BytesIO(_colorful_poster_bytes()), "poster.png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 415
    assert response.get_json()["error"] == {
        "code": "unsupported_upload",
        "message": UNSUPPORTED_MRI_SLICE_MESSAGE,
    }
    assert spy_manager.calls == 0


def test_no_tumor_class_never_runs_segmentation():
    assert BrainAssessmentService.should_generate_segmentation("glioma") is True
    assert BrainAssessmentService.should_generate_segmentation("no_tumor") is False
