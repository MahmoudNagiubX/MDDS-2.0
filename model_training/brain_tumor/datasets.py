"""Manifest-backed PyTorch datasets for the prepared BRISC splits."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from PIL import Image
from torch.utils.data import Dataset
from torchvision.transforms import (
    ColorJitter,
    Compose,
    InterpolationMode,
    Normalize,
    RandomAffine,
    Resize,
    ToTensor,
)
from torchvision.transforms import functional as TF

from model_training.data_utils import binary_mask_values
from model_training.training_utils import ROOT


SOURCE_ROOT = ROOT / "data/raw/brisc2025/kaggle_v6/brisc2025"
MANIFEST_ROOT = ROOT / "data/manifests/brain"
CLASS_MAPPING = {"0": "glioma", "1": "meningioma", "2": "no_tumor", "3": "pituitary"}
IMAGE_MEAN = (0.485, 0.456, 0.406)
IMAGE_STD = (0.229, 0.224, 0.225)


def verify_class_mapping() -> None:
    actual = json.loads((MANIFEST_ROOT / "class_mapping.json").read_text(encoding="utf-8"))
    if actual != CLASS_MAPPING:
        raise ValueError(f"BRISC class mapping differs from the locked training mapping: {actual}")


def resolve_source_path(relative_path: str) -> Path:
    root = SOURCE_ROOT.resolve()
    path = (root / relative_path).resolve()
    try:
        path.relative_to(root)
    except ValueError as error:
        raise ValueError("Manifest path escapes the BRISC dataset directory.") from error
    if not path.is_file():
        raise FileNotFoundError(f"BRISC manifest file is missing: {relative_path}")
    return path


def _normalization() -> Normalize:
    return Normalize(mean=IMAGE_MEAN, std=IMAGE_STD)


def classification_transform(training: bool, size: int = 260) -> Any:
    transforms: list[Any] = [Resize((size, size), interpolation=InterpolationMode.BILINEAR)]
    if training:
        transforms.extend(
            [
                # Small rotations/translations preserve anatomy and avoid tumor-removing crops.
                RandomAffine(
                    degrees=7,
                    translate=(0.03, 0.03),
                    scale=(0.95, 1.05),
                    interpolation=InterpolationMode.BILINEAR,
                    fill=0,
                ),
                ColorJitter(brightness=0.05, contrast=0.05),
            ]
        )
    transforms.extend([ToTensor(), _normalization()])
    return Compose(transforms)


class ClassificationManifestDataset(Dataset):
    def __init__(self, manifest: Path, training: bool = False, size: int = 260):
        verify_class_mapping()
        self.rows = pd.read_csv(manifest)
        required = {"relative_image_path", "class_label", "class_index"}
        if not required.issubset(self.rows.columns):
            raise ValueError(f"Classification manifest is missing fields: {sorted(required - set(self.rows.columns))}")
        self.transform = classification_transform(training, size)
        for row in self.rows.itertuples(index=False):
            if CLASS_MAPPING[str(int(row.class_index))] != str(row.class_label):
                raise ValueError(f"Class label/index mismatch in {manifest.name}.")

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int, str]:
        row = self.rows.iloc[index]
        path = resolve_source_path(str(row["relative_image_path"]))
        with Image.open(path) as opened:
            image = opened.convert("RGB")
        tensor = self.transform(image)
        if tensor.shape != (3, 260, 260) or not torch.isfinite(tensor).all():
            raise ValueError(f"Invalid classifier tensor for source item {row.get('source_id', index)}.")
        return tensor, int(row["class_index"]), str(row["relative_image_path"])


class SegmentationManifestDataset(Dataset):
    def __init__(self, manifest: Path, training: bool = False, size: int = 256):
        verify_class_mapping()
        self.rows = pd.read_csv(manifest)
        required = {"relative_image_path", "relative_mask_path", "class_label", "class_index"}
        if not required.issubset(self.rows.columns):
            raise ValueError(f"Segmentation manifest is missing fields: {sorted(required - set(self.rows.columns))}")
        self.training = training
        self.size = size
        self.image_jitter = ColorJitter(brightness=0.05, contrast=0.05) if training else None
        self.to_tensor = ToTensor()
        self.normalize = _normalization()
        for row in self.rows.itertuples(index=False):
            if CLASS_MAPPING[str(int(row.class_index))] != str(row.class_label):
                raise ValueError(f"Segmentation class label/index mismatch in {manifest.name}.")

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, torch.Tensor, int, str]:
        row = self.rows.iloc[index]
        image_path = resolve_source_path(str(row["relative_image_path"]))
        mask_path = resolve_source_path(str(row["relative_mask_path"]))
        with Image.open(image_path) as opened_image, Image.open(mask_path) as opened_mask:
            image = opened_image.convert("RGB")
            source_mask = opened_mask.convert("L")
            if image.size != source_mask.size:
                raise ValueError(f"Image/mask dimensions differ for {row['source_id']}.")
            binary = binary_mask_values(np.asarray(source_mask, dtype=np.uint8))
            mask = Image.fromarray(binary * 255, mode="L")
            original_size = image.size
            image = image.resize((self.size, self.size), Image.Resampling.BILINEAR)
            mask = mask.resize((self.size, self.size), Image.Resampling.NEAREST)

        if self.training:
            angle, translate, scale, shear = RandomAffine.get_params(
                degrees=(-7.0, 7.0),
                translate=(0.03, 0.03),
                scale_ranges=(0.95, 1.05),
                shears=None,
                img_size=[self.size, self.size],
            )
            image = TF.affine(
                image, angle, translate, scale, shear,
                interpolation=InterpolationMode.BILINEAR, fill=0,
            )
            mask = TF.affine(
                mask, angle, translate, scale, shear,
                interpolation=InterpolationMode.NEAREST, fill=0,
            )
            image = self.image_jitter(image)

        image_tensor = self.normalize(self.to_tensor(image))
        mask_array = np.asarray(mask, dtype=np.uint8)
        mask_tensor = torch.from_numpy(np.ascontiguousarray((mask_array >= 128).astype(np.float32)))[None, :, :]
        if image_tensor.shape != (3, self.size, self.size) or mask_tensor.shape != (1, self.size, self.size):
            raise ValueError(f"Invalid image/mask tensor shape for {row['source_id']}.")
        if not torch.isfinite(image_tensor).all() or not torch.isfinite(mask_tensor).all():
            raise ValueError(f"Non-finite image/mask tensor for {row['source_id']}.")
        if not set(torch.unique(mask_tensor).tolist()).issubset({0.0, 1.0}):
            raise ValueError(f"Non-binary mask tensor for {row['source_id']}.")
        if original_size != (int(row["image_width"]), int(row["image_height"])):
            raise ValueError(f"Image dimensions differ from manifest for {row['source_id']}.")
        return image_tensor, mask_tensor, int(row["class_index"]), str(row["relative_image_path"])
