import numpy as np
import pytest
from PIL import Image

torch = pytest.importorskip("torch")

from model_training.data_utils import (
    load_brain_classification_tensor,
    load_brain_segmentation_tensors,
)


def test_classification_loader_returns_normalized_rgb_chw_tensor(tmp_path):
    image = np.zeros((24, 32, 3), dtype=np.uint8)
    image[:, :16, 0] = 255
    path = tmp_path / "brain.png"
    Image.fromarray(image, mode="RGB").save(path)

    result = load_brain_classification_tensor(path)

    assert tuple(result.shape) == (3, 260, 260)
    assert result.dtype == torch.float32
    assert torch.isfinite(result).all()
    assert result.min() < 0 and result.max() > 0


def test_segmentation_loader_keeps_mask_binary_and_resizes_nearest(tmp_path):
    image = np.zeros((32, 40, 3), dtype=np.uint8)
    image[8:24, 10:30, :] = 200
    mask = np.zeros((32, 40), dtype=np.uint8)
    mask[8:24, 10:30] = 255
    mask[8, 10] = 127
    image_path = tmp_path / "brain.png"
    mask_path = tmp_path / "mask.png"
    Image.fromarray(image, mode="RGB").save(image_path)
    Image.fromarray(mask, mode="L").save(mask_path)

    image_tensor, mask_tensor = load_brain_segmentation_tensors(image_path, mask_path)

    assert tuple(image_tensor.shape) == (3, 256, 256)
    assert tuple(mask_tensor.shape) == (1, 256, 256)
    assert set(torch.unique(mask_tensor).tolist()) == {0.0, 1.0}
    assert torch.isfinite(image_tensor).all()
    assert torch.isfinite(mask_tensor).all()


def test_segmentation_loader_rejects_unmatched_image_and_mask_dimensions(tmp_path):
    image_path = tmp_path / "brain.png"
    mask_path = tmp_path / "mask.png"
    Image.new("RGB", (16, 16)).save(image_path)
    Image.new("L", (15, 16)).save(mask_path)

    with pytest.raises(ValueError, match="dimensions differ"):
        load_brain_segmentation_tensors(image_path, mask_path)
