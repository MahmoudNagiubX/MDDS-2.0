"""Small, deterministic helpers for dataset cleaning and split validation."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Sequence

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold


CARDIO_SOURCE_COLUMNS = (
    "id", "age", "gender", "height", "weight", "ap_hi", "ap_lo",
    "cholesterol", "gluc", "smoke", "alco", "active", "cardio",
)

DIABETES_TARGET = "Diabetes_binary"
DIABETES_ID = "ID"

KIDNEY_NUMERIC_COLUMNS = (
    "age", "bp", "bgr", "bu", "sc", "sod", "pot", "hemo",
    "pcv", "wc", "rc",
)
KIDNEY_CATEGORICAL_COLUMNS = (
    "sg", "al", "su", "rbc", "pc", "pcc", "ba", "htn", "dm",
    "cad", "appet", "pe", "ane",
)
KIDNEY_TARGET = "class"
MISSING_CATEGORY = "__MISSING__"

BRISC_CLASS_TO_INDEX = {
    "glioma": 0,
    "meningioma": 1,
    "no_tumor": 2,
    "pituitary": 3,
}
BRISC_LABEL_ALIASES = {
    "gl": "glioma",
    "glioma": "glioma",
    "me": "meningioma",
    "meningioma": "meningioma",
    "no tumor": "no_tumor",
    "no_tumor": "no_tumor",
    "notumor": "no_tumor",
    "notumour": "no_tumor",
    "pi": "pituitary",
    "pituitary": "pituitary",
    "pituitary tumor": "pituitary",
}


def prepare_cardiovascular(source: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Validate cardio_train.csv and add the three documented derived features."""
    missing_columns = sorted(set(CARDIO_SOURCE_COLUMNS) - set(source.columns))
    if missing_columns:
        raise ValueError(f"Cardiovascular CSV is missing columns: {missing_columns}")

    frame = source.loc[:, CARDIO_SOURCE_COLUMNS].copy()
    numeric_columns = [column for column in CARDIO_SOURCE_COLUMNS if column != "id"]
    for column in numeric_columns:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")

    invalid_by_rule = {
        "missing_or_non_numeric": frame[numeric_columns].isna().any(axis=1),
        "age_outside_1_to_120_years": (frame["age"] < 365.25)
        | (frame["age"] > 120 * 365.25),
        "non_positive_height": frame["height"] <= 0,
        "non_positive_weight": frame["weight"] <= 0,
        # These deliberately broad mmHg limits remove obvious unit/entry errors
        # while retaining unusual but potentially valid clinical extremes.
        "systolic_pressure_outside_30_to_300_mmhg":
            (frame["ap_hi"] < 30) | (frame["ap_hi"] > 300),
        "diastolic_pressure_outside_20_to_300_mmhg":
            (frame["ap_lo"] < 20) | (frame["ap_lo"] > 300),
        "diastolic_exceeds_systolic": frame["ap_lo"] > frame["ap_hi"],
        "invalid_gender_code": ~frame["gender"].isin({1, 2}),
        "invalid_cholesterol_code": ~frame["cholesterol"].isin({1, 2, 3}),
        "invalid_glucose_code": ~frame["gluc"].isin({1, 2, 3}),
        "invalid_binary_feature": pd.concat(
            [~frame[column].isin({0, 1}) for column in ("smoke", "alco", "active")],
            axis=1,
        ).any(axis=1),
        "invalid_target": ~frame["cardio"].isin({0, 1}),
    }
    invalid = pd.DataFrame(invalid_by_rule, index=frame.index)
    keep = ~invalid.any(axis=1)
    removed_by_rule = {
        name: int(mask.sum()) for name, mask in invalid_by_rule.items()
    }
    removed_by_rule["overlapping_rule_hits"] = int(
        (invalid.sum(axis=1).clip(lower=1) - 1).sum()
    )

    valid_source = frame.loc[keep].copy()
    duplicate_record_rows = valid_source.drop(columns=["id"]).duplicated(keep=False)
    duplicate_features = valid_source.drop(columns=["id", "cardio"])
    duplicate_rows = duplicate_features.duplicated(keep=False)
    conflicting_groups = (
        valid_source.loc[duplicate_rows]
        .groupby(list(duplicate_features.columns), dropna=False)["cardio"]
        .nunique()
    )

    frame = valid_source
    frame["sample_id"] = frame.pop("id").astype("int64").astype(str)
    frame["age_years"] = frame.pop("age") / 365.25
    frame["bmi"] = frame["weight"] / (frame["height"] / 100.0) ** 2
    frame["pulse_pressure"] = frame["ap_hi"] - frame["ap_lo"]

    # Keep the source's nominal codes as strings for CatBoost's categorical path.
    categorical_columns = ("gender", "cholesterol", "gluc", "smoke", "alco", "active")
    for column in categorical_columns:
        frame[column] = frame[column].astype("int64").astype(str)
    frame["cardio"] = frame["cardio"].astype("int64")

    output_columns = [
        "sample_id", "age_years", "gender", "height", "weight", "ap_hi",
        "ap_lo", "cholesterol", "gluc", "smoke", "alco", "active", "bmi",
        "pulse_pressure", "cardio",
    ]
    cleaned = frame.loc[:, output_columns].reset_index(drop=True)
    audit = {
        "source_rows": int(len(source)),
        "cleaned_rows": int(len(cleaned)),
        "removed_rows": int((~keep).sum()),
        "removed_by_rule": removed_by_rule,
        "target_counts": {
            str(key): int(value)
            for key, value in cleaned["cardio"].value_counts().sort_index().items()
        },
        "duplicate_record_rows_excluding_id": int(duplicate_record_rows.sum()),
        "duplicate_feature_rows": int(duplicate_rows.sum()),
        "duplicate_feature_groups": int(
            duplicate_features.loc[duplicate_rows].drop_duplicates().shape[0]
        ),
        "conflicting_label_groups": int((conflicting_groups > 1).sum()),
        "pressure_extreme_review_counts_kept": {
            "systolic_below_50_or_above_300": int(
                ((cleaned["ap_hi"] < 50) | (cleaned["ap_hi"] > 300)).sum()
            ),
            "diastolic_below_30_or_above_200": int(
                ((cleaned["ap_lo"] < 30) | (cleaned["ap_lo"] > 200)).sum()
            ),
        },
    }
    return cleaned, audit


def prepare_diabetes(source: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Retain the UCI binary target and exclude its record ID from model inputs."""
    required = {DIABETES_ID, DIABETES_TARGET}
    missing_columns = sorted(required - set(source.columns))
    if missing_columns:
        raise ValueError(f"UCI diabetes CSV is missing columns: {missing_columns}")

    frame = source.copy()
    target = pd.to_numeric(frame[DIABETES_TARGET], errors="coerce")
    invalid_target = target.isna() | ~target.isin({0, 1})
    feature_columns = [
        column for column in frame.columns if column not in {DIABETES_ID, DIABETES_TARGET}
    ]
    if not feature_columns:
        raise ValueError("UCI diabetes CSV has no feature columns.")

    for column in feature_columns:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    bad_feature_rows = frame[feature_columns].isna().any(axis=1)
    valid_domains = {
        **{
            column: {0, 1}
            for column in (
                "HighBP", "HighChol", "CholCheck", "Smoker", "Stroke",
                "HeartDiseaseorAttack", "PhysActivity", "Fruits", "Veggies",
                "HvyAlcoholConsump", "AnyHealthcare", "NoDocbcCost",
                "DiffWalk", "Sex",
            )
            if column in feature_columns
        },
        "GenHlth": {1, 2, 3, 4, 5},
        "Age": set(range(1, 14)),
        "Education": set(range(1, 7)),
        "Income": set(range(1, 9)),
    }
    invalid_domain = pd.Series(False, index=frame.index)
    invalid_by_feature = {}
    for column, allowed in valid_domains.items():
        if column in feature_columns:
            bad = frame[column].notna() & ~frame[column].isin(allowed)
            invalid_domain |= bad
            invalid_by_feature[column] = int(bad.sum())
    for column in ("MentHlth", "PhysHlth"):
        if column in feature_columns:
            invalid = frame[column].notna() & ~frame[column].between(0, 30)
            invalid_domain |= invalid
            invalid_by_feature[f"{column}_outside_0_to_30"] = int(invalid.sum())
    invalid_rows = invalid_target | bad_feature_rows | invalid_domain
    cleaned = pd.DataFrame({"sample_id": frame[DIABETES_ID].astype(str)})
    for column in feature_columns:
        cleaned[column] = frame[column]
    cleaned["target"] = target
    cleaned = cleaned.loc[~invalid_rows].copy()
    cleaned["target"] = cleaned["target"].astype("int64")
    cleaned = cleaned.reset_index(drop=True)

    audit = {
        "source_rows": int(len(source)),
        "cleaned_rows": int(len(cleaned)),
        "removed_rows": int(invalid_rows.sum()),
        "invalid_target_rows": int(invalid_target.sum()),
        "rows_with_missing_or_non_numeric_features": int(bad_feature_rows.sum()),
        "invalid_category_or_range_rows": int(invalid_domain.sum()),
        "invalid_category_or_range_by_feature": invalid_by_feature,
        "id_unique": bool(frame[DIABETES_ID].nunique(dropna=False) == len(frame)),
        "missing_values_by_feature": {
            column: int(frame[column].isna().sum()) for column in feature_columns
        },
        "target_counts": {
            str(key): int(value)
            for key, value in cleaned["target"].value_counts().sort_index().items()
        },
    }
    feature_frame = frame[feature_columns]
    duplicate_record_rows = frame.drop(columns=[DIABETES_ID]).duplicated(keep=False)
    duplicate_rows = feature_frame.duplicated(keep=False)
    conflict_counts = (
        frame.loc[duplicate_rows]
        .groupby(feature_columns, dropna=False)[DIABETES_TARGET]
        .nunique()
    )
    audit["duplicate_feature_rows"] = int(duplicate_rows.sum())
    audit["duplicate_record_rows_excluding_id"] = int(duplicate_record_rows.sum())
    audit["duplicate_feature_groups"] = int(
        feature_frame.loc[duplicate_rows].drop_duplicates().shape[0]
    )
    audit["conflicting_label_groups"] = int((conflict_counts > 1).sum())
    return cleaned, audit


def prepare_kidney(source: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Normalize UCI CKD text/missing values while retaining CatBoost-friendly data."""
    frame = source.copy()
    frame.columns = [str(column).strip().lower() for column in frame.columns]
    # UCI's current CSV labels these two count fields with explicit ``b``
    # prefixes; retain compact names used in the historic data dictionary.
    frame = frame.rename(columns={"wbcc": "wc", "rbcc": "rc"})
    required = set(KIDNEY_NUMERIC_COLUMNS) | set(KIDNEY_CATEGORICAL_COLUMNS) | {KIDNEY_TARGET}
    missing_columns = sorted(required - set(frame.columns))
    if missing_columns:
        raise ValueError(f"UCI kidney CSV is missing columns: {missing_columns}")

    missing_tokens = {"", "?", "na", "n/a", "nan", "null", "none"}
    for column in required:
        if frame[column].dtype == object or pd.api.types.is_string_dtype(frame[column]):
            normalized = frame[column].map(
                lambda value: value.strip() if isinstance(value, str) else value
            )
            frame[column] = normalized.map(
                lambda value: np.nan
                if isinstance(value, str) and value.strip().lower() in missing_tokens
                else value
            )

    target = frame[KIDNEY_TARGET].astype("string").str.strip().str.lower()
    invalid_target = target.isna() | ~target.isin({"ckd", "notckd"})
    missing_before = {
        column: int(frame[column].isna().sum())
        for column in KIDNEY_NUMERIC_COLUMNS + KIDNEY_CATEGORICAL_COLUMNS
    }

    output = pd.DataFrame(
        {"source_row_number": (frame.index.to_series().astype(int) + 1).astype(str)},
        index=frame.index,
    )
    for column in KIDNEY_NUMERIC_COLUMNS:
        output[column] = pd.to_numeric(frame[column], errors="coerce")
    for column in KIDNEY_CATEGORICAL_COLUMNS:
        values = frame[column]
        if column == "sg":
            def format_specific_gravity(value: Any) -> str:
                if pd.isna(value):
                    return MISSING_CATEGORY
                try:
                    return f"{float(value):.3f}"
                except (TypeError, ValueError):
                    return str(value).strip()

            output[column] = values.map(format_specific_gravity)
        else:
            def format_category(value: Any) -> str:
                if pd.isna(value):
                    return MISSING_CATEGORY
                if isinstance(value, (int, float, np.integer, np.floating)):
                    number = float(value)
                    return str(int(number)) if number.is_integer() else str(number)
                text = str(value).strip().lower()
                try:
                    number = float(text)
                    return str(int(number)) if number.is_integer() else str(number)
                except ValueError:
                    return text

            output[column] = values.map(format_category)
    output["target"] = target
    valid = ~invalid_target
    output = output.loc[valid].reset_index(drop=True)

    missing_by_feature = {
        column: int(output[column].isna().sum())
        if column in KIDNEY_NUMERIC_COLUMNS
        else int((output[column] == MISSING_CATEGORY).sum())
        for column in KIDNEY_NUMERIC_COLUMNS + KIDNEY_CATEGORICAL_COLUMNS
    }
    audit = {
        "source_rows": int(len(source)),
        "cleaned_rows": int(len(output)),
        "removed_rows": int(invalid_target.sum()),
        "invalid_target_rows": int(invalid_target.sum()),
        "missing_before_normalization": missing_before,
        "missing_by_feature": missing_by_feature,
        "duplicate_feature_rows": int(
            output.drop(columns=["source_row_number", "target"]).duplicated(keep=False).sum()
        ),
        "target_counts": {
            str(key): int(value)
            for key, value in output["target"].value_counts().sort_index().items()
        },
    }
    return output, audit


def _canonical_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        if not math.isfinite(number):
            return None
        return int(number) if number.is_integer() else number
    if isinstance(value, str):
        return value.strip()
    return str(value)


def make_duplicate_group_ids(
    frame: pd.DataFrame, feature_columns: Sequence[str]
) -> pd.Series:
    """Hash identical feature vectors, deliberately excluding target and row IDs."""
    missing_columns = sorted(set(feature_columns) - set(frame.columns))
    if missing_columns:
        raise ValueError(f"Cannot fingerprint missing features: {missing_columns}")

    identifiers = []
    for values in frame.loc[:, feature_columns].itertuples(index=False, name=None):
        canonical = [_canonical_value(value) for value in values]
        encoded = json.dumps(canonical, ensure_ascii=False, separators=(",", ":"))
        identifiers.append(hashlib.sha256(encoded.encode("utf-8")).hexdigest())
    return pd.Series(identifiers, index=frame.index, name="duplicate_group_id")


def assign_three_way_splits(
    frame: pd.DataFrame,
    target_column: str,
    group_column: str,
    seed: int = 42,
) -> pd.Series:
    """Approximate 70/15/15 with one stratified seven-fold grouped pass.

    Two folds each produce approximately 14.3% validation and test data; the
    remaining five produce approximately 71.4% training data. This stays close
    to the requested proportions while avoiding repeated full-data split runs.
    """
    if target_column not in frame or group_column not in frame:
        raise ValueError("The target and duplicate-group columns must exist.")
    if frame[target_column].nunique(dropna=True) < 2:
        raise ValueError("A stratified split requires at least two target classes.")
    group_count = frame[group_column].nunique(dropna=False)
    if group_count < 20:
        raise ValueError(
            f"At least 20 distinct duplicate groups are required; found {group_count}."
        )

    splitter = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=seed)
    fold_assignment = np.full(len(frame), -1, dtype=np.int16)
    labels = frame[target_column].to_numpy()
    groups = frame[group_column].astype(str).to_numpy()
    dummy = np.zeros((len(frame), 1), dtype=np.uint8)
    for fold, (_, held_out) in enumerate(splitter.split(dummy, labels, groups)):
        fold_assignment[held_out] = fold

    if (fold_assignment < 0).any():
        raise RuntimeError("The grouped split did not assign every row to a fold.")

    split_values = np.full(len(frame), "train", dtype=object)
    split_values[fold_assignment == 0] = "test"
    split_values[fold_assignment == 1] = "validation"
    result = pd.Series(split_values, index=frame.index, name="split")
    group_splits = pd.DataFrame(
        {"group": groups, "split": result.to_numpy()}
    ).groupby("group", sort=False)["split"].nunique()
    if (group_splits > 1).any():
        raise RuntimeError("A duplicate feature group crossed split boundaries.")
    return result


def map_brisc_class(label: Any) -> tuple[str, int]:
    """Map BRISC labels/codes to the fixed MDDS class order."""
    key = " ".join(str(label).strip().lower().replace("_", " ").split())
    canonical = BRISC_LABEL_ALIASES.get(key)
    if canonical is None:
        canonical = BRISC_LABEL_ALIASES.get(str(label).strip().lower())
    if canonical is None:
        raise ValueError(f"Unrecognized BRISC class label: {label!r}")
    return canonical, BRISC_CLASS_TO_INDEX[canonical]


def binary_mask_values(mask: np.ndarray) -> np.ndarray:
    """Convert an anti-aliased grayscale annotation to binary labels 0/1.

    BRISC masks are grayscale PNGs with edge values between the dark background
    and bright tumor region. A fixed midpoint threshold is used before any
    resizing; callers must use nearest-neighbor interpolation afterward.
    """
    values = np.asarray(mask)
    if values.ndim != 2:
        raise ValueError(f"Expected a 2D grayscale mask, received shape {values.shape}.")
    if values.size == 0 or not np.issubdtype(values.dtype, np.integer):
        raise ValueError("Expected a non-empty integer grayscale mask.")
    if int(values.min()) < 0 or int(values.max()) > 255:
        raise ValueError("Expected an 8-bit grayscale mask with values from 0 to 255.")
    unique_values = set(np.unique(values).tolist())
    if unique_values.issubset({0, 1}) or unique_values.issubset({0, 255}):
        return (values > 0).astype(np.uint8)
    return (values >= 128).astype(np.uint8)


def image_dhash64(image: Any) -> int:
    """Return a simple 64-bit difference hash for duplicate candidate search."""
    from PIL import Image

    if isinstance(image, (str, bytes)) or hasattr(image, "__fspath__"):
        with Image.open(image) as opened:
            source = opened.convert("L")
            tiny = source.resize((9, 8), Image.Resampling.LANCZOS)
            pixels = np.asarray(tiny, dtype=np.uint8)
    elif isinstance(image, Image.Image):
        tiny = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = np.asarray(tiny, dtype=np.uint8)
    else:
        pixels = np.asarray(image)
        if pixels.ndim == 3:
            pixels = np.asarray(Image.fromarray(pixels).convert("L").resize(
                (9, 8), Image.Resampling.LANCZOS
            ))
        elif pixels.ndim == 2 and pixels.shape != (8, 9):
            pixels = np.asarray(
                Image.fromarray(pixels.astype(np.uint8)).convert("L").resize(
                    (9, 8), Image.Resampling.LANCZOS
                )
            )
        if pixels.shape != (8, 9):
            raise ValueError("Perceptual hash input must be a readable image.")
    bits = pixels[:, 1:] >= pixels[:, :-1]
    result = 0
    for bit in bits.reshape(-1):
        result = (result << 1) | int(bit)
    return result


def load_brain_classification_tensor(path: Any, size: int = 260) -> Any:
    """Load one MRI as an ImageNet-normalized RGB CHW tensor for EfficientNet."""
    import torch
    from PIL import Image

    with Image.open(path) as opened:
        image = opened.convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
        array = np.asarray(image, dtype=np.float32) / 255.0
    array = (array - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array(
        [0.229, 0.224, 0.225], dtype=np.float32
    )
    return torch.from_numpy(np.ascontiguousarray(array.transpose(2, 0, 1)))


def load_brain_segmentation_tensors(
    image_path: Any, mask_path: Any, size: int = 256
) -> tuple[Any, Any]:
    """Load a synchronized MRI/mask pair for binary U-Net segmentation."""
    import torch
    from PIL import Image

    with Image.open(image_path) as opened_image, Image.open(mask_path) as opened_mask:
        image = opened_image.convert("RGB")
        mask = opened_mask.convert("L")
        if image.size != mask.size:
            raise ValueError(
                f"Image and mask dimensions differ: {image.size} vs {mask.size}."
            )
        binary = binary_mask_values(np.asarray(mask, dtype=np.uint8))
        binary_image = Image.fromarray(binary * 255, mode="L")
        resized_image = image.resize((size, size), Image.Resampling.BILINEAR)
        resized_mask = binary_image.resize((size, size), Image.Resampling.NEAREST)
        image_array = np.asarray(resized_image, dtype=np.float32) / 255.0
        mask_array = (np.asarray(resized_mask, dtype=np.uint8) > 0).astype(np.float32)

    image_array = (image_array - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array(
        [0.229, 0.224, 0.225], dtype=np.float32
    )
    image_tensor = torch.from_numpy(
        np.ascontiguousarray(image_array.transpose(2, 0, 1))
    )
    mask_tensor = torch.from_numpy(np.ascontiguousarray(mask_array[None, :, :]))
    return image_tensor, mask_tensor
