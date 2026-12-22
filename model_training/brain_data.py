"""BRISC inventory, leakage-controlled manifests, and image loader checks."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter
from sklearn.model_selection import StratifiedGroupKFold

from model_training.data_utils import (
    BRISC_CLASS_TO_INDEX,
    binary_mask_values,
    image_dhash64,
    load_brain_classification_tensor,
    load_brain_segmentation_tensors,
    map_brisc_class,
)


class _UnionFind:
    def __init__(self, values: list[str]) -> None:
        self.parent = {value: value for value in values}
        self.rank = {value: 0 for value in values}

    def find(self, value: str) -> str:
        parent = self.parent[value]
        if parent != value:
            self.parent[value] = self.find(parent)
        return self.parent[value]

    def union(self, left: str, right: str) -> None:
        a, b = self.find(left), self.find(right)
        if a == b:
            return
        if self.rank[a] < self.rank[b]:
            a, b = b, a
        self.parent[b] = a
        if self.rank[a] == self.rank[b]:
            self.rank[a] += 1


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_file(root: Path, value: str) -> Path:
    relative = Path(str(value).replace("\\", "/"))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Unsafe BRISC manifest path: {value!r}")
    return root.joinpath(*relative.parts)


def _pixel_sha256(path: Path) -> tuple[str, tuple[int, int]]:
    with Image.open(path) as source:
        rgb = source.convert("RGB")
        dimensions = rgb.size
        content = rgb.tobytes()
    digest = hashlib.sha256()
    digest.update(f"RGB:{dimensions[0]}x{dimensions[1]}:".encode("ascii"))
    digest.update(content)
    return digest.hexdigest(), dimensions


def _candidate_perceptual_pairs(hashes: dict[str, int]) -> set[tuple[str, str]]:
    """Index dHashes by four 16-bit bands instead of comparing all image pairs."""
    bands: dict[tuple[int, int], list[str]] = defaultdict(list)
    for sample_id, value in hashes.items():
        for band in range(4):
            bands[(band, (value >> (band * 16)) & 0xFFFF)].append(sample_id)

    pairs: set[tuple[str, str]] = set()
    for members in bands.values():
        if len(members) < 2:
            continue
        for index, left in enumerate(members[:-1]):
            for right in members[index + 1 :]:
                pairs.add((left, right) if left < right else (right, left))
    return pairs


def _ssim_small(left: np.ndarray, right: np.ndarray) -> float:
    """Compute structural similarity on cached 64x64 grayscale thumbnails."""
    first = left.astype(np.float32)
    second = right.astype(np.float32)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    first_mean = gaussian_filter(first, sigma=1.5)
    second_mean = gaussian_filter(second, sigma=1.5)
    first_variance = gaussian_filter(first * first, sigma=1.5) - first_mean**2
    second_variance = gaussian_filter(second * second, sigma=1.5) - second_mean**2
    covariance = gaussian_filter(first * second, sigma=1.5) - first_mean * second_mean
    values = (
        (2 * first_mean * second_mean + c1) * (2 * covariance + c2)
    ) / (
        (first_mean**2 + second_mean**2 + c1)
        * (first_variance + second_variance + c2)
    )
    return float(values.mean())


def _assign_train_validation(
    train: pd.DataFrame,
    target_column: str,
    group_column: str,
    seed: int = 42,
) -> pd.Series:
    if train[group_column].nunique() < 7:
        raise ValueError("Too few duplicate groups for a stable grouped validation split.")
    folds = np.full(len(train), -1, dtype=np.int16)
    splitter = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=seed)
    y = train[target_column].to_numpy()
    groups = train[group_column].astype(str).to_numpy()
    dummy = np.zeros((len(train), 1), dtype=np.uint8)
    for fold, (_, held_out) in enumerate(splitter.split(dummy, y, groups)):
        folds[held_out] = fold
    if (folds < 0).any():
        raise RuntimeError("Not all BRISC training rows received a validation fold.")
    # One of seven folds forms an approximately 14.3% validation set.
    return pd.Series(
        np.where(folds == 0, "validation", "train"),
        index=train.index,
        name="prepared_split",
    )


def prepare_brisc(
    source_root: Path,
    manifest_root: Path,
    qc_root: Path,
    seed: int = 42,
) -> dict[str, Any]:
    """Audit BRISC v6 and write task manifests without copying source images."""
    source_root = source_root.resolve()
    manifest_root.mkdir(parents=True, exist_ok=True)
    qc_root.mkdir(parents=True, exist_ok=True)
    csv_path = source_root / "manifest.csv"
    json_path = source_root / "manifest.json"
    if not csv_path.is_file() or not json_path.is_file():
        raise FileNotFoundError("BRISC official CSV and JSON manifests are required.")

    manifest = pd.read_csv(csv_path, dtype={"index": str})
    if manifest["relative_path"].duplicated().any():
        raise ValueError("BRISC official manifest has duplicate relative paths.")
    required = {
        "relative_path", "filename", "task", "split", "tumor_code", "tumor_label",
        "is_mask", "width", "height", "file_size_bytes", "sha256",
    }
    missing_columns = sorted(required - set(manifest.columns))
    if missing_columns:
        raise ValueError(f"BRISC manifest missing columns: {missing_columns}")

    manifest_file_checks = 0
    missing_files: list[str] = []
    hash_mismatches: list[str] = []
    for row in manifest.itertuples(index=False):
        path = _relative_file(source_root, row.relative_path)
        if not path.is_file():
            missing_files.append(str(row.relative_path))
            continue
        manifest_file_checks += 1
        if _sha256(path) != str(row.sha256).lower():
            hash_mismatches.append(str(row.relative_path))
    if missing_files or hash_mismatches:
        raise ValueError(
            f"BRISC manifest verification failed: missing={len(missing_files)}, "
            f"sha256_mismatches={len(hash_mismatches)}."
        )
    print(f"BRISC: verified checksums for {manifest_file_checks:,} source files.", flush=True)

    class_rows = manifest.loc[manifest["task"].eq("classification")].copy()
    segmentation = manifest.loc[manifest["task"].eq("segmentation")].copy()
    segmentation_images = segmentation.loc[~segmentation["is_mask"].astype(bool)].copy()
    segmentation_masks = segmentation.loc[segmentation["is_mask"].astype(bool)].copy()
    if len(class_rows) != 6000:
        raise ValueError(f"Expected 6,000 BRISC classification rows, found {len(class_rows)}.")
    if len(segmentation_images) != len(segmentation_masks):
        raise ValueError("BRISC has a different number of segmentation images and masks.")

    class_by_filename: dict[str, dict[str, Any]] = {}
    decoded_pixel_hashes: dict[str, str] = {}
    dhashes: dict[str, int] = {}
    grayscale_thumbnails: dict[str, np.ndarray] = {}
    classification_rows: list[dict[str, Any]] = []
    class_id_codes = {
        "gl": "glioma",
        "me": "meningioma",
        "no": "no_tumor",
        "nt": "no_tumor",
        "pi": "pituitary",
    }
    for row in class_rows.itertuples(index=False):
        canonical_label, class_index = map_brisc_class(row.tumor_label)
        if class_id_codes.get(str(row.tumor_code).lower()) != canonical_label:
            raise ValueError(f"BRISC filename class code and label disagree: {row.filename}")
        if str(row.split).lower() not in {"train", "test"}:
            raise ValueError(f"Unexpected BRISC official split: {row.split!r}")
        path = _relative_file(source_root, row.relative_path)
        pixel_hash, dimensions = _pixel_sha256(path)
        if dimensions != (int(row.width), int(row.height)):
            raise ValueError(f"BRISC manifest dimensions disagree for {row.filename}.")
        source_id = Path(str(row.filename)).stem
        if source_id in class_by_filename:
            raise ValueError(f"Repeated BRISC sample identifier: {source_id}")
        class_by_filename[source_id] = {
            "source_id": source_id,
            "class_label": canonical_label,
            "class_index": class_index,
            "official_split": str(row.split).lower(),
            "relative_image_path": Path(str(row.relative_path).replace("\\", "/")).as_posix(),
            "source_sha256": str(row.sha256).lower(),
            "pixel_sha256": pixel_hash,
        }
        decoded_pixel_hashes[source_id] = pixel_hash
        dhashes[source_id] = image_dhash64(path)
        with Image.open(path) as source_image:
            grayscale_thumbnails[source_id] = np.asarray(
                source_image.convert("L").resize(
                    (64, 64), Image.Resampling.BILINEAR
                ),
                dtype=np.uint8,
            )
        classification_rows.append(class_by_filename[source_id])
    print(f"BRISC: decoded {len(classification_rows):,} classification images.", flush=True)

    # Verify paired segmentation image/mask basenames, task labels and dimensions.
    masks_by_pair: dict[tuple[str, str], Any] = {}
    for row in segmentation_masks.itertuples(index=False):
        key = (str(row.split).lower(), Path(str(row.filename)).stem)
        if key in masks_by_pair:
            raise ValueError(f"Duplicate BRISC mask pair key: {key!r}")
        masks_by_pair[key] = row

    mask_pixel_value_counts = np.zeros(256, dtype=np.int64)
    mask_pair_count = 0
    empty_mask_count = 0
    corrupt_image_count = 0
    corrupt_mask_count = 0
    segmentation_rows: list[dict[str, Any]] = []
    segmentation_source_ids: set[str] = set()
    for row in segmentation_images.itertuples(index=False):
        source_id = Path(str(row.filename)).stem
        key = (str(row.split).lower(), source_id)
        mask_row = masks_by_pair.pop(key, None)
        if mask_row is None:
            raise ValueError(f"No filename-matched mask for BRISC image {row.filename}.")
        source = class_by_filename.get(source_id)
        if source is None:
            raise ValueError(f"Segmentation image has no classification source: {row.filename}")
        label, class_index = map_brisc_class(row.tumor_label)
        if (label, class_index, str(row.split).lower()) != (
            source["class_label"], source["class_index"], source["official_split"]
        ):
            raise ValueError(f"Cross-task label/split mismatch for BRISC source {source_id}.")
        image_path = _relative_file(source_root, row.relative_path)
        mask_path = _relative_file(source_root, mask_row.relative_path)
        try:
            with Image.open(image_path) as image, Image.open(mask_path) as mask:
                image_rgb = image.convert("RGB")
                mask_gray = mask.convert("L")
                if image_rgb.size != mask_gray.size:
                    raise ValueError(f"Image/mask dimensions differ for {source_id}.")
                mask_values = np.asarray(mask_gray, dtype=np.uint8)
                mask_pixel_value_counts += np.bincount(mask_values.ravel(), minlength=256)
                binary = binary_mask_values(mask_values)
                foreground = int(binary.sum())
                if foreground == 0:
                    empty_mask_count += 1
        except (OSError, ValueError):
            corrupt_image_count += int(not image_path.is_file())
            corrupt_mask_count += int(not mask_path.is_file())
            raise
        segmentation_source_ids.add(source_id)
        mask_pair_count += 1
        segmentation_rows.append(
            {
                "source_id": source_id,
                "class_label": label,
                "class_index": class_index,
                "official_split": str(row.split).lower(),
                "relative_image_path": Path(
                    str(row.relative_path).replace("\\", "/")
                ).as_posix(),
                "relative_mask_path": Path(
                    str(mask_row.relative_path).replace("\\", "/")
                ).as_posix(),
                "image_width": int(row.width),
                "image_height": int(row.height),
                "annotation_type": "source_binary_tumor_mask",
            }
        )
    if masks_by_pair:
        raise ValueError(f"BRISC has {len(masks_by_pair)} orphan segmentation masks.")
    if len(segmentation_rows) != 4793:
        raise ValueError(
            f"Expected 4,793 segmentation pairs, found {len(segmentation_rows)}."
        )
    print(f"BRISC: verified {mask_pair_count:,} image/mask pairs.", flush=True)

    # Validate official source manifest sidecars as well as individual assets.
    sidecar_checks = {}
    for filename in ("manifest.csv", "manifest.json"):
        sidecar = source_root / f"{filename}.sha256"
        expected = sidecar.read_text(encoding="ascii").strip().split()[0].lower()
        actual = _sha256(source_root / filename)
        sidecar_checks[filename] = {"verified": expected == actual, "sha256": actual}
        if expected != actual:
            raise ValueError(f"BRISC source {filename} checksum does not match its sidecar.")

    # Link exact pixel duplicates and low-distance dHash candidates with union-find.
    sample_ids = list(class_by_filename)
    groups = _UnionFind(sample_ids)
    by_pixel: dict[str, list[str]] = defaultdict(list)
    for sample_id, pixel_hash in decoded_pixel_hashes.items():
        by_pixel[pixel_hash].append(sample_id)
    exact_pixel_duplicate_groups = 0
    exact_pixel_duplicate_samples = 0
    for members in by_pixel.values():
        if len(members) > 1:
            exact_pixel_duplicate_groups += 1
            exact_pixel_duplicate_samples += len(members)
            for member in members[1:]:
                groups.union(members[0], member)

    # Near-duplicate candidates are found through 16-bit band collisions; only
    # verified dHash Hamming distance <= 3 is treated as a duplicate link.
    candidate_pairs = _candidate_perceptual_pairs(dhashes)
    near_pairs: list[tuple[str, str, int, float]] = []
    perceptual_candidates_within_threshold = 0
    for left, right in candidate_pairs:
        if decoded_pixel_hashes[left] == decoded_pixel_hashes[right]:
            continue
        distance = (dhashes[left] ^ dhashes[right]).bit_count()
        if distance <= 3:
            perceptual_candidates_within_threshold += 1
            similarity = _ssim_small(
                grayscale_thumbnails[left], grayscale_thumbnails[right]
            )
            if similarity >= 0.98:
                near_pairs.append((left, right, distance, similarity))
                groups.union(left, right)
    print(
        "BRISC: reviewed "
        f"{perceptual_candidates_within_threshold:,} perceptual candidates; "
        f"confirmed {len(near_pairs):,} near-duplicate pairs.",
        flush=True,
    )

    _write_near_duplicate_review_sheet(
        near_pairs, class_by_filename, source_root, qc_root
    )

    members_by_root: dict[str, list[str]] = defaultdict(list)
    for sample_id in sample_ids:
        members_by_root[groups.find(sample_id)].append(sample_id)
    group_by_sample: dict[str, str] = {}
    for members in members_by_root.values():
        group_digest = hashlib.sha256("\n".join(sorted(members)).encode("utf-8")).hexdigest()[:16]
        for sample_id in members:
            group_by_sample[sample_id] = group_digest

    source_splits: dict[str, set[str]] = defaultdict(set)
    label_sets: dict[str, set[str]] = defaultdict(set)
    for row in classification_rows:
        group_id = group_by_sample[row["source_id"]]
        source_splits[group_id].add(row["official_split"])
        label_sets[group_id].add(row["class_label"])
    leakage_groups = {group for group, values in source_splits.items() if len(values) > 1}
    contaminated_training_ids = {
        row["source_id"]
        for row in classification_rows
        if row["official_split"] == "train" and group_by_sample[row["source_id"]] in leakage_groups
    }
    test_group_counts = Counter(
        group_by_sample[row["source_id"]]
        for row in classification_rows
        if row["official_split"] == "test"
    )
    test_label_conflicts = {
        group for group, labels in label_sets.items()
        if len(labels) > 1 and group in set(test_group_counts)
    }

    # Only use the uncontaminated official training samples for development.
    train_base = [
        row for row in classification_rows
        if row["official_split"] == "train"
        and row["source_id"] not in contaminated_training_ids
    ]
    train_frame = pd.DataFrame(train_base)
    if train_frame.empty:
        raise ValueError("No leakage-controlled BRISC training images remain.")
    train_frame["duplicate_group_id"] = train_frame["source_id"].map(group_by_sample)
    train_frame["target"] = train_frame["class_index"].astype(int)
    train_frame["prepared_split"] = _assign_train_validation(
        train_frame, "target", "duplicate_group_id", seed
    )
    split_by_source_id = dict(zip(train_frame["source_id"], train_frame["prepared_split"]))

    classification_output = []
    for row in classification_rows:
        item = dict(row)
        item["duplicate_group_id"] = group_by_sample[row["source_id"]]
        if row["official_split"] == "test":
            item["split"] = "test"
            item["included_in_clean_split"] = True
        elif row["source_id"] in contaminated_training_ids:
            item["split"] = "excluded_train_test_duplicate"
            item["included_in_clean_split"] = False
        else:
            item["split"] = str(split_by_source_id[row["source_id"]])
            item["included_in_clean_split"] = True
        classification_output.append(item)
    class_out = pd.DataFrame(classification_output)

    segmentation_output = []
    for row in segmentation_rows:
        item = dict(row)
        item["duplicate_group_id"] = group_by_sample[row["source_id"]]
        if row["official_split"] == "test":
            item["split"] = "test"
            item["included_in_clean_split"] = True
        elif row["source_id"] in contaminated_training_ids:
            item["split"] = "excluded_train_test_duplicate"
            item["included_in_clean_split"] = False
        else:
            item["split"] = str(split_by_source_id[row["source_id"]])
            item["included_in_clean_split"] = True
        segmentation_output.append(item)
    seg_out = pd.DataFrame(segmentation_output)

    # Preserve every official test sample separately; the clean test keeps one
    # representative per duplicate group and omits groups with label conflicts.
    official_test = class_out.loc[class_out["official_split"].eq("test")].copy()
    clean_test = official_test.loc[
        ~official_test["duplicate_group_id"].isin(test_label_conflicts)
    ].drop_duplicates("duplicate_group_id", keep="first")
    class_out.loc[class_out["official_split"].eq("test")].to_csv(
        manifest_root / "classification_test_official.csv", index=False
    )
    clean_test.to_csv(manifest_root / "classification_test_clean.csv", index=False)
    class_out.loc[class_out["split"].eq("train")].to_csv(
        manifest_root / "classification_train.csv", index=False
    )
    class_out.loc[class_out["split"].eq("validation")].to_csv(
        manifest_root / "classification_validation.csv", index=False
    )
    seg_out.loc[seg_out["split"].eq("train")].to_csv(
        manifest_root / "segmentation_train.csv", index=False
    )
    seg_out.loc[seg_out["split"].eq("validation")].to_csv(
        manifest_root / "segmentation_validation.csv", index=False
    )
    seg_out.loc[seg_out["split"].eq("test")].to_csv(
        manifest_root / "segmentation_test.csv", index=False
    )
    if len(seg_out.loc[seg_out["split"].eq("test")]) != len(
        seg_out.loc[seg_out["official_split"].eq("test")]
    ):
        raise RuntimeError("The segmentation test set no longer matches the official partition.")

    # Verify cross-task split assignments and duplicate-group isolation.
    class_split_map = dict(zip(class_out["source_id"], class_out["split"]))
    cross_task_mismatches = sum(
        1 for row in segmentation_output
        if class_split_map.get(row["source_id"]) != row["split"]
    )
    if cross_task_mismatches:
        raise RuntimeError(f"{cross_task_mismatches} MRI samples cross task split boundaries.")
    for split_column in ("split",):
        train_group_set = set(class_out.loc[class_out[split_column].eq("train"), "duplicate_group_id"])
        validation_group_set = set(
            class_out.loc[class_out[split_column].eq("validation"), "duplicate_group_id"]
        )
        test_group_set = set(class_out.loc[class_out[split_column].eq("test"), "duplicate_group_id"])
        if train_group_set & validation_group_set or train_group_set & test_group_set or validation_group_set & test_group_set:
            raise RuntimeError("A BRISC duplicate group crosses prepared split boundaries.")

    class_mapping = {str(index): label for label, index in BRISC_CLASS_TO_INDEX.items()}
    (manifest_root / "class_mapping.json").write_text(
        json.dumps(class_mapping, indent=2) + "\n", encoding="utf-8"
    )
    (manifest_root / "image_preprocessing.json").write_text(
        json.dumps(
            {
                "classifier": {
                    "architecture": "EfficientNet-B2",
                    "width": 260,
                    "height": 260,
                    "color_mode": "RGB",
                    "resize_interpolation": "bilinear",
                    "scale": "float32 in [0, 1] before ImageNet normalization",
                    "mean": [0.485, 0.456, 0.406],
                    "std": [0.229, 0.224, 0.225],
                    "augmentation": "training-only, to be defined during training phase",
                },
                "segmentation": {
                    "architecture": "U-Net with ResNet34 encoder",
                    "width": 256,
                    "height": 256,
                    "image_color_mode": "RGB",
                    "image_resize_interpolation": "bilinear",
                    "image_mean": [0.485, 0.456, 0.406],
                    "image_std": [0.229, 0.224, 0.225],
                    "mask_encoding": "0=background, 1=tumor; source grayscale threshold >=128",
                    "mask_resize_interpolation": "nearest",
                    "empty_mask_policy": "not synthesized; no-tumor images have no source segmentation pair",
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    class_split_counts = {
        split: {
            "rows": int(len(group)),
            "classes": {str(k): int(v) for k, v in group["class_label"].value_counts().sort_index().items()},
        }
        for split, group in class_out.groupby("split", sort=True)
    }
    seg_split_counts = {
        split: {
            "rows": int(len(group)),
            "classes": {str(k): int(v) for k, v in group["class_label"].value_counts().sort_index().items()},
        }
        for split, group in seg_out.groupby("split", sort=True)
    }
    raw_split_counts = {
        split: {
            "rows": int(len(group)),
            "classes": {str(k): int(v) for k, v in group["tumor_label"].value_counts().sort_index().items()},
        }
        for split, group in class_rows.groupby("split", sort=True)
    }
    audit = {
        "source": "BRISC 2025 Kaggle dataset version 6",
        "source_root_relative_to_workspace": "data/raw/brisc2025/kaggle_v6/brisc2025",
        "official_source_files": {
            "manifest_csv_sha256": sidecar_checks["manifest.csv"]["sha256"],
            "manifest_json_sha256": sidecar_checks["manifest.json"]["sha256"],
        },
        "manifest_rows": int(len(manifest)),
        "manifest_files_checked": manifest_file_checks,
        "classification_samples": int(len(class_rows)),
        "classification_official_split_counts": raw_split_counts,
        "classification_prepared_split_counts": class_split_counts,
        "segmentation_image_count": int(len(segmentation_images)),
        "segmentation_mask_count": int(len(segmentation_masks)),
        "segmentation_pairs_verified": mask_pair_count,
        "segmentation_prepared_split_counts": seg_split_counts,
        "segmentation_classes": sorted(segmentation_images["tumor_label"].unique().tolist()),
        "no_tumor_segmentation_pair_count": int(
            segmentation_images["tumor_label"].astype(str).str.lower().isin({"no_tumor", "no tumor"}).sum()
        ),
        "empty_binary_mask_count": empty_mask_count,
        "mask_pixel_histogram": {
            "minimum_value": int(np.flatnonzero(mask_pixel_value_counts)[0]),
            "maximum_value": int(np.flatnonzero(mask_pixel_value_counts)[-1]),
            "intermediate_gray_pixel_count": int(mask_pixel_value_counts[1:255].sum()),
            "background_pixel_count": int(mask_pixel_value_counts[:128].sum()),
            "foreground_pixel_count": int(mask_pixel_value_counts[128:].sum()),
        },
        "image_dimensions": {
            "classification_unique_sizes": int(
                class_rows.groupby(["width", "height"]).ngroups
            ),
            "classification_most_common": [
                {"size": f"{width}x{height}", "count": int(count)}
                for (width, height), count in class_rows.groupby(["width", "height"]).size()
                .sort_values(ascending=False)
                .head(10)
                .items()
            ],
            "segmentation_unique_sizes": int(
                segmentation_images.groupby(["width", "height"]).ngroups
            ),
            "segmentation_most_common": [
                {"size": f"{width}x{height}", "count": int(count)}
                for (width, height), count in segmentation_images.groupby(["width", "height"]).size()
                .sort_values(ascending=False)
                .head(10)
                .items()
            ],
        },
        "corrupt_image_count": corrupt_image_count,
        "corrupt_mask_count": corrupt_mask_count,
        "exact_duplicate_pixel_groups": exact_pixel_duplicate_groups,
        "samples_in_exact_duplicate_pixel_groups": exact_pixel_duplicate_samples,
        "perceptual_candidate_pairs": int(len(candidate_pairs)),
        "perceptual_pairs_reviewed_dhash_hamming_le_3": int(perceptual_candidates_within_threshold),
        "verified_near_duplicate_pairs_ssim_ge_0_98": int(len(near_pairs)),
        "near_duplicate_cross_split_pairs": int(
            sum(
                class_by_filename[left]["official_split"]
                != class_by_filename[right]["official_split"]
                for left, right, _, _ in near_pairs
            )
        ),
        "duplicate_group_count": int(len(members_by_root)),
        "official_train_test_duplicate_groups": int(len(leakage_groups)),
        "contaminated_official_train_samples_excluded": int(len(contaminated_training_ids)),
        "official_test_rows_preserved": int(len(official_test)),
        "clean_test_rows": int(len(clean_test)),
        "official_test_duplicate_groups_collapsed": int(
            len(official_test) - len(official_test.drop_duplicates("duplicate_group_id"))
        ),
        "official_test_conflicting_label_groups_excluded_from_clean_test": int(
            len(test_label_conflicts)
        ),
        "class_mapping": class_mapping,
        "patient_level_ids_available": False,
        "patient_independence_claim": "not established; grouping uses pixels/perceptual hashes only",
        "cross_task_split_mismatches": cross_task_mismatches,
        "duplicate_group_max_size": int(max(map(len, members_by_root.values()), default=0)),
        "source_manifest_checksums_verified": sidecar_checks,
        "limitations": [
            "BRISC metadata does not provide trustworthy patient identifiers.",
            "Duplicate-group separation is a safeguard and cannot establish patient-level independence.",
            "Official test partition is preserved; a separate deduplicated clean test manifest is provided.",
        ],
    }
    (manifest_root / "brisc_audit.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    _write_contact_sheet(class_by_filename, segmentation_rows, source_root, qc_root)
    _smoke_test_loaders(class_out, seg_out, source_root, manifest_root)
    return audit


def _write_contact_sheet(
    classification: dict[str, dict[str, Any]],
    segmentation: list[dict[str, Any]],
    source_root: Path,
    qc_root: Path,
) -> None:
    segmentation_by_id = {row["source_id"]: row for row in segmentation}
    selected: list[tuple[str, dict[str, Any], dict[str, Any] | None]] = []
    for label in ("glioma", "meningioma", "pituitary", "no_tumor"):
        candidates = [
            row for row in classification.values()
            if row["class_label"] == label and row["official_split"] == "train"
        ]
        item = sorted(candidates, key=lambda row: row["source_id"])[0]
        selected.append((label, item, segmentation_by_id.get(item["source_id"])))

    tile_size = 300
    sheet = Image.new("RGB", (tile_size * 3, 130 + tile_size * 4), "white")
    draw = ImageDraw.Draw(sheet)
    labels = ["Source MRI", "Source mask", "Mask overlay"]
    for column, label in enumerate(labels):
        draw.text((column * tile_size + 10, 10), label, fill="black")
    for row_index, (label, item, seg) in enumerate(selected):
        y = 35 + row_index * tile_size
        draw.text((10, y), label.replace("_", " ").title(), fill="black")
        image_path = _relative_file(source_root, item["relative_image_path"])
        with Image.open(image_path) as source:
            image = source.convert("RGB").resize((tile_size, tile_size), Image.Resampling.BILINEAR)
        sheet.paste(image, (0, y + 20))
        if seg is not None:
            mask_path = _relative_file(source_root, seg["relative_mask_path"])
            with Image.open(mask_path) as source_mask:
                mask_raw = np.asarray(source_mask.convert("L"), dtype=np.uint8)
            mask_array = binary_mask_values(mask_raw)
            mask_image = Image.fromarray(mask_array * 255, mode="L").resize(
                (tile_size, tile_size), Image.Resampling.NEAREST
            )
            sheet.paste(mask_image.convert("RGB"), (tile_size, y + 20))
            overlay = image.copy()
            red_layer = Image.new("RGB", overlay.size, (255, 0, 0))
            alpha = mask_image.point(lambda value: 120 if value else 0)
            overlay = Image.composite(red_layer, overlay, alpha)
            sheet.paste(overlay, (2 * tile_size, y + 20))
        else:
            draw.text((tile_size + 12, y + 40), "No source mask (no-tumor class)", fill="black")
            sheet.paste(image, (2 * tile_size, y + 20))
    sheet.save(qc_root / "brisc_contact_sheet.png")


def _write_near_duplicate_review_sheet(
    pairs: list[tuple[str, str, int, float]],
    classification: dict[str, dict[str, Any]],
    source_root: Path,
    qc_root: Path,
) -> None:
    cross_split = [
        pair for pair in pairs
        if classification[pair[0]]["official_split"]
        != classification[pair[1]]["official_split"]
    ]
    if not cross_split:
        return
    selected = sorted(cross_split, key=lambda pair: (-pair[3], pair[2]))[:8]
    tile_width, tile_height = 240, 190
    sheet = Image.new("RGB", (2 * tile_width, len(selected) * tile_height), "white")
    draw = ImageDraw.Draw(sheet)
    for row_index, (left, right, distance, similarity) in enumerate(selected):
        for column, sample_id in enumerate((left, right)):
            y = row_index * tile_height
            info = classification[sample_id]
            path = _relative_file(source_root, info["relative_image_path"])
            with Image.open(path) as source:
                image = source.convert("RGB").resize(
                    (tile_width, tile_height - 28), Image.Resampling.BILINEAR
                )
            sheet.paste(image, (column * tile_width, y + 28))
            prefix = f"{info['official_split']} dHash={distance} SSIM={similarity:.3f}"
            draw.text((column * tile_width + 3, y + 3), prefix, fill="black")
            draw.text(
                (column * tile_width + 3, y + 15),
                sample_id[:36],
                fill="black",
            )
    sheet.save(qc_root / "brisc_near_duplicate_verified_samples.png")


def _smoke_test_loaders(
    classification: pd.DataFrame,
    segmentation: pd.DataFrame,
    source_root: Path,
    manifest_root: Path,
) -> None:
    import torch
    from segmentation_models_pytorch import Unet
    from torchvision.models import efficientnet_b2

    class_rows = classification.loc[
        classification["split"].isin({"train", "validation"})
    ].drop_duplicates("class_label", keep="first")
    class_tensors = [
        load_brain_classification_tensor(_relative_file(source_root, row.relative_image_path))
        for row in class_rows.itertuples(index=False)
    ]
    class_batch = torch.stack(class_tensors)
    class_indices = class_rows["class_index"].astype(int).to_numpy()
    if class_batch.ndim != 4 or tuple(class_batch.shape[1:]) != (3, 260, 260):
        raise RuntimeError(f"Classifier batch has unexpected shape {tuple(class_batch.shape)}.")
    if not torch.isfinite(class_batch).all() or set(class_indices) != set(range(4)):
        raise RuntimeError("Classifier batch has invalid values or incomplete class coverage.")

    seg_rows = segmentation.loc[
        segmentation["split"].isin({"train", "validation"})
    ].drop_duplicates("class_label", keep="first")
    pairs = [
        load_brain_segmentation_tensors(
            _relative_file(source_root, row.relative_image_path),
            _relative_file(source_root, row.relative_mask_path),
        )
        for row in seg_rows.itertuples(index=False)
    ]
    image_batch = torch.stack([pair[0] for pair in pairs])
    mask_batch = torch.stack([pair[1] for pair in pairs])
    if tuple(image_batch.shape[1:]) != (3, 256, 256):
        raise RuntimeError(f"Segmenter image batch has unexpected shape {tuple(image_batch.shape)}.")
    if tuple(mask_batch.shape[1:]) != (1, 256, 256):
        raise RuntimeError(f"Segmenter mask batch has unexpected shape {tuple(mask_batch.shape)}.")
    if not torch.isfinite(image_batch).all() or not torch.isfinite(mask_batch).all():
        raise RuntimeError("Brain loader smoke batch contains NaN or infinite values.")
    if not set(torch.unique(mask_batch).cpu().tolist()).issubset({0.0, 1.0}):
        raise RuntimeError("Segmenter smoke batch is not binary.")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    classifier = efficientnet_b2(weights=None, num_classes=4).to(device).eval()
    with torch.inference_mode():
        classification_logits = classifier(class_batch[:1].to(device))
    if tuple(classification_logits.shape) != (1, 4) or not torch.isfinite(classification_logits).all():
        raise RuntimeError("EfficientNet-B2 did not return finite four-class logits.")
    del classifier
    if device.type == "cuda":
        torch.cuda.empty_cache()

    segmenter = Unet(
        encoder_name="resnet34",
        encoder_weights=None,
        in_channels=3,
        classes=1,
        activation=None,
    ).to(device).eval()
    with torch.inference_mode():
        segmentation_logits = segmenter(image_batch[:1].to(device))
    expected_output_shape = (1, 1, 256, 256)
    if tuple(segmentation_logits.shape) != expected_output_shape:
        raise RuntimeError(
            f"ResNet34 U-Net returned shape {tuple(segmentation_logits.shape)}, "
            f"expected {expected_output_shape}."
        )
    if not torch.isfinite(segmentation_logits).all():
        raise RuntimeError("ResNet34 U-Net returned non-finite logits.")
    del segmenter
    if device.type == "cuda":
        torch.cuda.synchronize()
        cuda_tensor_result = torch.isfinite(
            torch.ones((64, 64), device=device).matmul(torch.ones((64, 64), device=device))
        ).all().item()
        if not cuda_tensor_result:
            raise RuntimeError("CUDA tensor smoke operation returned a non-finite value.")
        torch.cuda.empty_cache()
    result = {
        "classification_batch_shape": list(class_batch.shape),
        "classification_classes": class_indices.tolist(),
        "classification_value_range": [float(class_batch.min()), float(class_batch.max())],
        "segmentation_image_batch_shape": list(image_batch.shape),
        "segmentation_mask_batch_shape": list(mask_batch.shape),
        "segmentation_mask_values": sorted(torch.unique(mask_batch).cpu().tolist()),
        "efficientnet_b2_output_shape": list(classification_logits.shape),
        "resnet34_unet_output_shape": list(segmentation_logits.shape),
        "device_used_for_tensor_smoke": str(device),
        "pretrained_weights_downloaded": False,
        "model_training_performed": False,
    }
    (manifest_root / "brain_loader_smoke.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
