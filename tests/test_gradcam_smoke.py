"""Exercise Grad-CAM geometry with a tiny synthetic CNN and image."""

import numpy as np
import pytest
from PIL import Image

torch = pytest.importorskip("torch")
from torch import nn

from model_training.brain_tumor import train_efficientnet_b2 as classifier_training


class TinyClassifier(nn.Module):
    def __init__(self):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 8, kernel_size=3, padding=1),
            nn.ReLU(),
        )
        self.classifier = nn.Linear(8, 4)

    def forward(self, images):
        features = self.features(images)
        return self.classifier(features.mean(dim=(2, 3)))


class SyntheticImageDataset:
    def __init__(self, image_tensor):
        self.image_tensor = image_tensor

    def __getitem__(self, index):
        return self.image_tensor, 1, "sample.png"


def test_gradcam_is_finite_and_aligned_to_the_resized_image(tmp_path, monkeypatch):
    source_root = tmp_path / "images"
    source_root.mkdir()
    pixels = np.zeros((512, 512, 3), dtype=np.uint8)
    pixels[128:384, 128:384, :] = 180
    Image.fromarray(pixels, mode="RGB").save(source_root / "sample.png")
    monkeypatch.setattr(classifier_training, "SOURCE_ROOT", source_root)
    monkeypatch.setattr(classifier_training, "ROOT", tmp_path)

    image_tensor = torch.rand(3, 260, 260)
    output_path = tmp_path / "gradcam.png"
    result = classifier_training._gradcam_one(
        TinyClassifier(),
        SyntheticImageDataset(image_tensor),
        index=0,
        target_class=2,
        output_path=output_path,
        label_info={"predicted": 2},
        device=torch.device("cpu"),
    )

    assert result["heatmap_shape"] == [260, 260]
    assert np.isfinite([result["heatmap_min"], result["heatmap_max"]]).all()
    assert result["heatmap_min"] == pytest.approx(0.0)
    assert result["heatmap_max"] == pytest.approx(1.0)
    assert result["overlay_path"] == "gradcam.png"
    assert output_path.is_file()
