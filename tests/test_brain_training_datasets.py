import json

import numpy as np
import pandas as pd
import pytest
from PIL import Image

torch = pytest.importorskip("torch")

from model_training.brain_tumor import datasets as brain_datasets


def _prepare_manifest_tree(tmp_path, monkeypatch):
    source_root = tmp_path / "source"
    source_root.mkdir()
    manifest_root = tmp_path / "manifests"
    manifest_root.mkdir()
    monkeypatch.setattr(brain_datasets, "SOURCE_ROOT", source_root)
    monkeypatch.setattr(brain_datasets, "MANIFEST_ROOT", manifest_root)
    (manifest_root / "class_mapping.json").write_text(
        json.dumps(brain_datasets.CLASS_MAPPING), encoding="utf-8"
    )
    image = np.zeros((24, 32, 3), dtype=np.uint8)
    image[4:20, 7:25, 0] = 180
    mask = np.zeros((24, 32), dtype=np.uint8)
    mask[6:18, 9:24] = 255
    image_path = source_root / "glioma" / "sample.png"
    mask_path = source_root / "glioma" / "sample_mask.png"
    image_path.parent.mkdir()
    Image.fromarray(image, mode="RGB").save(image_path)
    Image.fromarray(mask, mode="L").save(mask_path)
    return source_root


def test_classification_manifest_dataset_has_verified_order_and_shape(tmp_path, monkeypatch):
    _prepare_manifest_tree(tmp_path, monkeypatch)
    manifest = tmp_path / "classification.csv"
    pd.DataFrame(
        [{"relative_image_path": "glioma/sample.png", "class_label": "glioma", "class_index": 0}]
    ).to_csv(manifest, index=False)

    dataset = brain_datasets.ClassificationManifestDataset(manifest, training=False)
    image, class_index, relative_path = dataset[0]

    assert tuple(image.shape) == (3, 260, 260)
    assert image.dtype == torch.float32
    assert torch.isfinite(image).all()
    assert class_index == 0
    assert relative_path == "glioma/sample.png"


def test_segmentation_manifest_dataset_keeps_binary_mask_and_dimensions(tmp_path, monkeypatch):
    _prepare_manifest_tree(tmp_path, monkeypatch)
    manifest = tmp_path / "segmentation.csv"
    pd.DataFrame(
        [{
            "source_id": "synthetic-fixture",
            "relative_image_path": "glioma/sample.png",
            "relative_mask_path": "glioma/sample_mask.png",
            "class_label": "glioma",
            "class_index": 0,
            "image_width": 32,
            "image_height": 24,
        }]
    ).to_csv(manifest, index=False)

    dataset = brain_datasets.SegmentationManifestDataset(manifest, training=False)
    image, mask, class_index, relative_path = dataset[0]

    assert tuple(image.shape) == (3, 256, 256)
    assert tuple(mask.shape) == (1, 256, 256)
    assert set(torch.unique(mask).tolist()) == {0.0, 1.0}
    assert class_index == 0
    assert relative_path == "glioma/sample.png"


def test_manifest_path_escape_is_rejected(tmp_path, monkeypatch):
    source_root = tmp_path / "source"
    source_root.mkdir()
    monkeypatch.setattr(brain_datasets, "SOURCE_ROOT", source_root)

    with pytest.raises(ValueError, match="escapes"):
        brain_datasets.resolve_source_path("../outside.png")
