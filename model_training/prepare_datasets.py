"""Acquire the selected public datasets and build local training manifests."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import pandas as pd
import numpy as np
from sklearn.model_selection import StratifiedGroupKFold

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model_training.data_utils import (
    BRISC_CLASS_TO_INDEX,
    DIABETES_TARGET,
    KIDNEY_CATEGORICAL_COLUMNS,
    KIDNEY_NUMERIC_COLUMNS,
    KIDNEY_TARGET,
    assign_three_way_splits,
    make_duplicate_group_ids,
    prepare_cardiovascular,
    prepare_diabetes,
    prepare_kidney,
)
from model_training.brain_data import prepare_brisc


ROOT = Path(__file__).resolve().parents[1]
RAW_ROOT = ROOT / "data" / "raw"
PROCESSED_ROOT = ROOT / "data" / "processed"
MANIFEST_ROOT = ROOT / "data" / "manifests"
REGISTRY_PATH = ROOT / "configs" / "dataset_manifest.json"
SEED = 42

DATASETS = {
    "cardiovascular": {
        "source_type": "kaggle",
        "owner": "sulianova",
        "slug": "cardiovascular-disease-dataset",
        "page_url": "https://www.kaggle.com/datasets/sulianova/cardiovascular-disease-dataset",
        "target_definition": "cardio=0/1 is the recorded cardiovascular-disease label; this is not a prospective risk estimate.",
    },
    "diabetes": {
        "source_type": "uci",
        "uci_id": 891,
        "page_url": "https://archive.ics.uci.edu/dataset/891/cdc+diabetes+health+indicators",
        "target_definition": "Diabetes_binary=0 no diabetes; 1 prediabetes or diabetes.",
    },
    "kidney": {
        "source_type": "uci",
        "uci_id": 336,
        "page_url": "https://archive.ics.uci.edu/dataset/336/chronic+kidney+disease",
        "target_definition": "class is ckd or notckd.",
    },
    "brisc2025": {
        "source_type": "kaggle",
        "owner": "briscdataset",
        "slug": "brisc2025",
        "page_url": "https://www.kaggle.com/datasets/briscdataset/brisc2025",
        "target_definition": "Four classes: glioma, meningioma, no_tumor, pituitary; masks annotate binary tumor regions.",
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_registry() -> dict[str, Any]:
    if REGISTRY_PATH.is_file():
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    return {
        "random_seed": SEED,
        "datasets": {
            name: {
                "name": name,
                "source_url": details["page_url"],
                "source_type": details["source_type"],
                "source_version": None,
                "download_date_utc": None,
                "license_or_access_terms": "unknown until source metadata is checked",
                "raw_location": f"data/raw/{name}/",
                "source_sha256": None,
                "raw_sample_count": None,
                "cleaned_sample_count": None,
                "removed_sample_count": None,
                "task": None,
                "target_definition": details["target_definition"],
                "train_sample_count": None,
                "validation_sample_count": None,
                "test_sample_count": None,
                "split_seed": SEED,
                "feature_schema_path": f"data/manifests/{name}/feature_schema.json",
                "known_limitations": [],
                "status": "pending",
            }
            for name, details in DATASETS.items()
        },
    }


def save_registry(registry: dict[str, Any]) -> None:
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(
        json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def download_to_path(url: str, destination: Path) -> tuple[int, str]:
    """Stream a public source to a new file; never replace an existing raw file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        return destination.stat().st_size, sha256_file(destination)

    temporary = destination.with_name(destination.name + ".partial")
    if temporary.exists():
        raise FileExistsError(
            f"Incomplete download already exists at {temporary}; inspect it before retrying."
        )

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "MDDS-2.0 dataset-preparation/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response, temporary.open("xb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        temporary.replace(destination)
    except (urllib.error.URLError, TimeoutError, OSError):
        temporary.unlink(missing_ok=True)
        raise
    return destination.stat().st_size, sha256_file(destination)


def extract_zip_safely(archive: Path, destination: Path) -> int:
    """Extract a verified ZIP without path traversal or overwriting prior output."""
    marker = destination / ".mdds-extraction-complete"
    if marker.is_file():
        return sum(1 for path in destination.rglob("*") if path.is_file() and path != marker)
    if destination.exists() and any(destination.iterdir()):
        raise FileExistsError(
            f"Extraction directory is non-empty without a completion marker: {destination}"
        )
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    extracted = 0
    try:
        with zipfile.ZipFile(archive) as source:
            corrupt = source.testzip()
            if corrupt:
                raise ValueError(f"Archive CRC check failed for {corrupt}")
            for member in source.infolist():
                relative = PurePosixPath(member.filename)
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError(f"Unsafe archive member path: {member.filename!r}")
                target = (destination / Path(*relative.parts)).resolve()
                if not target.is_relative_to(root):
                    raise ValueError(f"Archive member escapes extraction directory: {member.filename!r}")
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                mode = (member.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    raise ValueError(f"Symbolic links are not accepted in dataset archives: {member.filename!r}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open(member) as input_file, target.open("xb") as output_file:
                    shutil.copyfileobj(input_file, output_file)
                extracted += 1
        marker.write_text(f"archive_sha256={sha256_file(archive)}\n", encoding="ascii")
    except Exception:
        # Keep any partial extraction visible for review; the next run will refuse overwrite.
        raise
    return extracted


def fetch_uci_metadata(uci_id: int) -> dict[str, Any]:
    url = f"https://archive.ics.uci.edu/api/dataset?id={uci_id}"
    request = urllib.request.Request(url, headers={"User-Agent": "MDDS-2.0 dataset-preparation/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    # The current UCI API returns an HTTP-style integer status (200) and nests
    # dataset metadata under ``data``; older examples used a top-level record.
    if str(payload.get("status", "")).lower() not in {"200", "success", "ok"}:
        raise RuntimeError(f"UCI metadata request failed for dataset {uci_id}.")
    data = payload.get("data") or payload
    if not data.get("data_url"):
        raise RuntimeError(f"UCI dataset {uci_id} did not provide a raw data URL.")
    return data


def fetch_kaggle_metadata(owner: str, slug: str) -> dict[str, Any]:
    url = f"https://www.kaggle.com/api/v1/datasets/view/{owner}/{slug}"
    request = urllib.request.Request(url, headers={"User-Agent": "MDDS-2.0 dataset-preparation/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    version = payload.get("currentVersionNumber") or payload.get("versionNumber")
    if not version:
        raise RuntimeError(f"Kaggle did not return a current version for {owner}/{slug}.")
    return payload


def public_kaggle_download_url(owner: str, slug: str, version: int) -> str:
    query = urllib.parse.urlencode({"datasetVersionNumber": version})
    return f"https://www.kaggle.com/api/v1/datasets/download/{owner}/{slug}?{query}"


def acquire_uci(name: str, details: dict[str, Any], registry: dict[str, Any]) -> None:
    metadata = fetch_uci_metadata(int(details["uci_id"]))
    raw_dir = RAW_ROOT / name
    raw_dir.mkdir(parents=True, exist_ok=True)
    metadata_path = raw_dir / "source_metadata.json"
    if not metadata_path.exists():
        metadata_path.write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    source_url = str(metadata["data_url"])
    destination = raw_dir / "data.csv"
    size, checksum = download_to_path(source_url, destination)
    if size == 0:
        raise ValueError(f"UCI returned an empty raw file for dataset {details['uci_id']}.")

    item = registry["datasets"][name]
    if int(details["uci_id"]) == 336:
        access_terms = "UCI dataset page declares CC BY 4.0."
    elif int(details["uci_id"]) == 891:
        access_terms = (
            "UCI page points to the source dataset license; linked Kaggle source declares CC0 1.0. "
            "Verify terms for any redistribution of upstream CDC-derived data."
        )
    else:
        access_terms = "See UCI dataset page; terms were not independently resolved."
    item.update(
        {
            "source_version": metadata.get("last_updated") or metadata.get("year_of_dataset_creation"),
            "download_date_utc": utc_now(),
            "license_or_access_terms": access_terms,
            "raw_location": destination.relative_to(ROOT).as_posix(),
            "source_download_url": source_url,
            "source_sha256": checksum,
            "source_file_bytes": size,
            "raw_sample_count": metadata.get("num_instances"),
            "source_feature_count": metadata.get("num_features"),
            "target_definition": details["target_definition"],
            "status": "downloaded",
        }
    )
    print(f"{name}: downloaded {size:,} bytes; sha256={checksum}")


def acquire_kaggle(name: str, details: dict[str, Any], registry: dict[str, Any]) -> None:
    metadata = fetch_kaggle_metadata(details["owner"], details["slug"])
    version = int(metadata.get("currentVersionNumber") or metadata["versionNumber"])
    raw_dir = RAW_ROOT / name
    raw_dir.mkdir(parents=True, exist_ok=True)
    archive = raw_dir / f"kaggle_v{version}.zip"
    url = public_kaggle_download_url(details["owner"], details["slug"], version)
    size, checksum = download_to_path(url, archive)
    if not zipfile.is_zipfile(archive):
        raise ValueError(
            f"Kaggle's public download endpoint did not return a ZIP for {name}; "
            "no credentials were used."
        )
    extracted_count = extract_zip_safely(archive, raw_dir / f"kaggle_v{version}")
    item = registry["datasets"][name]
    license_name = metadata.get("licenseName") or "unknown"
    limitations = list(item.get("known_limitations") or [])
    if license_name.strip().lower() in {"unknown", ""}:
        limitations.append("Kaggle source metadata does not declare a redistribution license.")
    item.update(
        {
            "source_version": version,
            "download_date_utc": utc_now(),
            "source_last_updated": metadata.get("lastUpdated"),
            "license_or_access_terms": license_name,
            "raw_location": archive.relative_to(ROOT).as_posix(),
            "source_sha256": checksum,
            "archive_bytes": size,
            "source_reported_bytes": metadata.get("totalBytes"),
            "extracted_file_count": extracted_count,
            "target_definition": details["target_definition"],
            "known_limitations": limitations,
            "status": "downloaded",
        }
    )
    (raw_dir / "source_metadata.json").write_text(
        json.dumps(
            {
                "owner": details["owner"],
                "slug": details["slug"],
                "version": version,
                "title": metadata.get("title"),
                "license": license_name,
                "last_updated": metadata.get("lastUpdated"),
                "reported_bytes": metadata.get("totalBytes"),
                "archive_bytes": size,
                "archive_sha256": checksum,
                "download_date_utc": item["download_date_utc"],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"{name}: Kaggle v{version}, {size:,} bytes, {extracted_count:,} files; sha256={checksum}")


def acquire_all(selected: list[str] | None = None) -> int:
    registry = load_registry()
    failures = []
    for name in selected or list(DATASETS):
        details = DATASETS[name]
        try:
            if details["source_type"] == "uci":
                acquire_uci(name, details, registry)
            else:
                acquire_kaggle(name, details, registry)
        except Exception as error:
            registry["datasets"][name].update(
                {
                    "status": "blocked_or_failed",
                    "download_date_utc": utc_now(),
                    "acquisition_error": type(error).__name__,
                    "known_limitations": list(
                        registry["datasets"][name].get("known_limitations") or []
                    )
                    + [str(error)[:300]],
                }
            )
            failures.append((name, type(error).__name__))
            print(f"{name}: acquisition failed ({type(error).__name__}); other datasets will continue.")
        finally:
            save_registry(registry)
    return 1 if failures else 0


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _distribution(values: pd.Series) -> dict[str, int]:
    return {str(key): int(value) for key, value in values.value_counts().sort_index().items()}


def _verify_group_splits(frame: pd.DataFrame, group_ids: pd.Series, splits: pd.Series) -> None:
    check = pd.DataFrame({"group": group_ids.astype(str), "split": splits.astype(str)})
    if (check.groupby("group", sort=False)["split"].nunique() > 1).any():
        raise RuntimeError("An identical feature group crossed a dataset split boundary.")


def _three_way_outputs(
    name: str,
    cleaned: pd.DataFrame,
    feature_columns: list[str],
    target_column: str,
    sample_id_column: str,
) -> dict[str, Any]:
    output_dir = PROCESSED_ROOT / name
    audit_dir = MANIFEST_ROOT / name
    output_dir.mkdir(parents=True, exist_ok=True)
    audit_dir.mkdir(parents=True, exist_ok=True)
    groups = make_duplicate_group_ids(cleaned, feature_columns)
    working = cleaned.copy()
    working["duplicate_group_id"] = groups
    working["split"] = assign_three_way_splits(
        working, target_column, "duplicate_group_id", seed=SEED
    )
    _verify_group_splits(working, groups, working["split"])

    row_manifest = working[[sample_id_column, "duplicate_group_id", "split"]].rename(
        columns={sample_id_column: "source_record_id"}
    )
    row_manifest.to_csv(audit_dir / "rows.csv", index=False)
    distributions: dict[str, Any] = {}
    split_counts = {}
    for split in ("train", "validation", "test"):
        subset = working.loc[working["split"].eq(split)]
        subset.loc[:, feature_columns + [target_column]].to_csv(
            output_dir / f"{split}.csv", index=False
        )
        counts = _distribution(subset[target_column])
        split_counts[split] = int(len(subset))
        distributions[split] = counts

    return {
        "row_counts": split_counts,
        "target_counts": distributions,
        "duplicate_group_count": int(groups.nunique()),
        "duplicate_rows": int(groups.duplicated(keep=False).sum()),
        "train_feature_order": feature_columns,
        "target_column": target_column,
        "sample_id_column": sample_id_column,
    }


def _cardiovascular_schema() -> dict[str, Any]:
    definitions = {
        "age_years": ("numeric", "years", "Source age in days divided by 365.25."),
        "gender": ("categorical", None, "Source code: 1=female, 2=male."),
        "height": ("numeric", "cm", "Measured height."),
        "weight": ("numeric", "kg", "Measured weight."),
        "ap_hi": ("numeric", "mmHg", "Systolic blood pressure."),
        "ap_lo": ("numeric", "mmHg", "Diastolic blood pressure."),
        "cholesterol": ("categorical", None, "1=normal, 2=above normal, 3=well above normal."),
        "gluc": ("categorical", None, "1=normal, 2=above normal, 3=well above normal."),
        "smoke": ("categorical", None, "0=no, 1=yes."),
        "alco": ("categorical", None, "0=no, 1=yes."),
        "active": ("categorical", None, "0=no, 1=yes."),
        "bmi": ("numeric", "kg/m^2", "Weight divided by squared height in metres."),
        "pulse_pressure": ("numeric", "mmHg", "Systolic minus diastolic pressure."),
    }
    category_mappings = {
        "gender": {"1": "female", "2": "male"},
        "cholesterol": {"1": "normal", "2": "above normal", "3": "well above normal"},
        "gluc": {"1": "normal", "2": "above normal", "3": "well above normal"},
        "smoke": {"0": "no", "1": "yes"},
        "alco": {"0": "no", "1": "yes"},
        "active": {"0": "no", "1": "yes"},
    }
    features = [
        {
            "name": name,
            "dtype": kind,
            "unit": unit,
            "description": description,
            "categories": category_mappings.get(name),
        }
        for name, (kind, unit, description) in definitions.items()
    ]
    return {
        "dataset": "Cardiovascular Disease dataset v1",
        "source": DATASETS["cardiovascular"]["page_url"],
        "task": "classification of recorded cardiovascular disease label",
        "features": features,
        "feature_order": list(definitions),
        "categorical_features": [name for name, (kind, _, _) in definitions.items() if kind == "categorical"],
        "target": {
            "name": "cardio",
            "mapping": {"0": "recorded absence", "1": "recorded presence"},
            "interpretation": "Cross-sectional recorded label; not a prospective 5- or 10-year risk estimate.",
        },
        "excluded_fields": {"id": "Source record identifier; never a model feature."},
        "missing_value_policy": "Rows with missing or non-numeric required inputs are excluded and counted.",
        "cleaning_rules": [
            "Age must convert to 1 through 120 years.",
            "Height and weight must be positive.",
            "Systolic pressure must be 30-300 mmHg and diastolic pressure 20-300 mmHg.",
            "Diastolic pressure greater than systolic pressure is rejected.",
            "Source categorical encodings and the binary target are validated.",
            "Valid unusual values are retained; pressure bounds target obvious unit/entry errors.",
        ],
        "derived_features": {
            "age_years": "age_days / 365.25",
            "bmi": "weight_kg / (height_cm / 100)^2",
            "pulse_pressure": "ap_hi - ap_lo",
        },
    }


def _diabetes_schema(source_metadata: dict[str, Any]) -> dict[str, Any]:
    variables = {
        variable.get("name"): variable
        for variable in source_metadata.get("variables", [])
        if isinstance(variable, dict)
    }
    excluded = {"ID", DIABETES_TARGET}
    feature_order = [
        name for name in variables
        if name not in excluded and variables[name].get("role") == "Feature"
    ]
    # Keep the source CSV order exactly, independent of API metadata order.
    raw_columns = list(pd.read_csv(RAW_ROOT / "diabetes" / "data.csv", nrows=0).columns)
    feature_order = [name for name in raw_columns if name in feature_order]
    categorical_binary = {
        "HighBP", "HighChol", "CholCheck", "Smoker", "Stroke", "HeartDiseaseorAttack",
        "PhysActivity", "Fruits", "Veggies", "HvyAlcoholConsump", "AnyHealthcare",
        "NoDocbcCost", "DiffWalk", "Sex",
    }
    features = []
    for name in feature_order:
        variable = variables.get(name, {})
        description = variable.get("description")
        dtype = str(variable.get("type", "Numeric")).lower()
        if name in categorical_binary:
            dtype = "categorical"
        elif dtype not in {"integer", "continuous", "real", "numeric"}:
            dtype = "numeric"
        features.append(
            {
                "name": name,
                "source_type": variable.get("type"),
                "dtype": dtype,
                "unit": None,
                "description": description,
                "categories": {"0": "no", "1": "yes"} if name in categorical_binary else None,
                "missing_value_policy": "No missing values observed in the downloaded release; reject missing input.",
            }
        )
    return {
        "dataset": "CDC Diabetes Health Indicators (UCI ID 891)",
        "source": DATASETS["diabetes"]["page_url"],
        "task": "Diabetes and Prediabetes Screening",
        "feature_order": feature_order,
        "features": features,
        "categorical_features": sorted(categorical_binary.intersection(feature_order)),
        "target": {
            "name": "target",
            "source_name": DIABETES_TARGET,
            "mapping": {"0": "no diabetes", "1": "prediabetes or diabetes"},
            "interpretation": "Self-reported survey target; not a confirmed type 2 diabetes diagnosis.",
        },
        "excluded_fields": {"ID": "UCI row identifier; excluded from model features."},
        "ordinal_fields": {
            "Age": "13 ordered age bands; code values are categories, not literal ages.",
            "GenHlth": "1=excellent through 5=poor.",
            "Education": "Ordered categories 1-6 as documented by UCI.",
            "Income": "Ordered categories 1-8 as documented by UCI; not a literal income value.",
        },
        "missing_value_policy": "The downloaded release has no missing values; preparation rejects missing values.",
        "screening_caveats": [
            "HeartDiseaseorAttack is a legitimate self-reported health-history feature, not the target itself.",
            "Age is an age-group code and must not be shown as a literal age.",
            "Features and target are cross-sectional survey responses.",
        ],
    }


def _kidney_schema(source_metadata: dict[str, Any], cleaned: pd.DataFrame) -> dict[str, Any]:
    variables = {
        variable.get("name"): variable
        for variable in source_metadata.get("variables", [])
        if isinstance(variable, dict)
    }
    source_aliases = {"wc": "wbcc", "rc": "rbcc"}
    features = []
    for name in list(KIDNEY_NUMERIC_COLUMNS) + list(KIDNEY_CATEGORICAL_COLUMNS):
        source_name = source_aliases.get(name, name)
        variable = variables.get(source_name, {})
        if name in KIDNEY_CATEGORICAL_COLUMNS:
            observed = sorted(
                str(value) for value in cleaned[name].dropna().unique()
                if str(value) != "__MISSING__"
            )
            features.append(
                {
                    "name": name,
                    "source_name": source_name,
                    "dtype": "categorical",
                    "unit": None,
                    "medical_meaning": variable.get("description"),
                    "accepted_categories": observed,
                    "missing_value_policy": "__MISSING__ category for CatBoost; not imputed globally.",
                    "user_facing_label": variable.get("description") or name,
                }
            )
        else:
            features.append(
                {
                    "name": name,
                    "source_name": source_name,
                    "dtype": "numeric",
                    "unit": None,
                    "medical_meaning": variable.get("description"),
                    "accepted_categories": None,
                    "missing_value_policy": "Keep NaN for CatBoost; no global imputation.",
                    "user_facing_label": variable.get("description") or name,
                }
            )
    return {
        "dataset": "Chronic Kidney Disease (UCI ID 336)",
        "source": DATASETS["kidney"]["page_url"],
        "task": "binary chronic kidney disease classification",
        "feature_order": list(KIDNEY_NUMERIC_COLUMNS) + list(KIDNEY_CATEGORICAL_COLUMNS),
        "features": features,
        "categorical_features": list(KIDNEY_CATEGORICAL_COLUMNS),
        "target": {
            "name": "target",
            "source_name": KIDNEY_TARGET,
            "mapping": {"0": "notckd", "1": "ckd"},
            "interpretation": "Small UCI sample; not evidence of clinical generalization.",
        },
        "excluded_fields": {
            "source_row_number": "Local source row index for reproducibility; not a patient identifier.",
        },
        "missing_value_policy": {
            "numeric": "Keep NaN for CatBoost.",
            "categorical": "Normalize missing markers to __MISSING__.",
            "zero": "Retain zero as a recorded value; never treat zero as missing.",
        },
        "unit_policy": "Units are unknown unless explicitly stated by the UCI data dictionary; no units are inferred.",
    }


def _run_catboost_pool_smokes(schemas: dict[str, dict[str, Any]]) -> dict[str, Any]:
    from catboost import Pool

    results = {}
    for name, schema in schemas.items():
        training_path = PROCESSED_ROOT / name / (
            "train_development.csv" if name == "kidney" else "train.csv"
        )
        sample = pd.read_csv(training_path, nrows=128)
        features = schema["feature_order"]
        target = schema["target"]["name"]
        pool = Pool(
            data=sample.loc[:, features],
            label=sample[target],
            cat_features=schema["categorical_features"],
        )
        if pool.num_col() != len(features) or pool.num_row() != len(sample):
            raise RuntimeError(f"CatBoost Pool shape verification failed for {name}.")
        results[name] = {
            "rows_loaded": int(pool.num_row()),
            "features": int(pool.num_col()),
            "categorical_features": schema["categorical_features"],
            "target_classes": _distribution(sample[target]),
            "training_only_smoke": True,
            "model_training_performed": False,
        }
    _write_json(MANIFEST_ROOT / "tabular_pool_smoke.json", results)
    return results


def prepare_tabular() -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Clean and split the three source CSVs without fitting any model."""
    source_paths = {
        "cardiovascular": RAW_ROOT / "cardiovascular" / "kaggle_v1" / "cardio_train.csv",
        "diabetes": RAW_ROOT / "diabetes" / "data.csv",
        "kidney": RAW_ROOT / "kidney" / "data.csv",
    }
    for path in source_paths.values():
        if not path.is_file():
            raise FileNotFoundError(f"Missing required acquired source file: {path}")

    results: dict[str, Any] = {}
    schemas: dict[str, dict[str, Any]] = {}
    raw_cardio = pd.read_csv(source_paths["cardiovascular"], sep=";")
    cardio, cardio_audit = prepare_cardiovascular(raw_cardio)
    cardio_features = [
        "age_years", "gender", "height", "weight", "ap_hi", "ap_lo",
        "cholesterol", "gluc", "smoke", "alco", "active", "bmi", "pulse_pressure",
    ]
    cardio_result = _three_way_outputs(
        "cardiovascular", cardio, cardio_features, "cardio", "sample_id"
    )
    schemas["cardiovascular"] = _cardiovascular_schema()
    results["cardiovascular"] = {
        **cardio_audit,
        **cardio_result,
        "raw_sha256": sha256_file(source_paths["cardiovascular"]),
        "source_file": source_paths["cardiovascular"].relative_to(ROOT).as_posix(),
    }
    _write_json(MANIFEST_ROOT / "cardiovascular" / "feature_schema.json", schemas["cardiovascular"])
    _write_json(MANIFEST_ROOT / "cardiovascular" / "split_metadata.json", results["cardiovascular"])

    raw_diabetes = pd.read_csv(source_paths["diabetes"])
    diabetes, diabetes_audit = prepare_diabetes(raw_diabetes)
    diabetes_features = [
        column for column in diabetes.columns if column not in {"sample_id", "target"}
    ]
    diabetes_result = _three_way_outputs(
        "diabetes", diabetes, diabetes_features, "target", "sample_id"
    )
    metadata_diabetes = json.loads(
        (RAW_ROOT / "diabetes" / "source_metadata.json").read_text(encoding="utf-8")
    )
    schemas["diabetes"] = _diabetes_schema(metadata_diabetes)
    counts = diabetes["target"].value_counts().sort_index()
    total = int(counts.sum())
    diabetes_result["positive_prevalence"] = float(counts.get(1, 0) / total)
    diabetes_result["negative_prevalence"] = float(counts.get(0, 0) / total)
    diabetes_result["majority_class_accuracy_baseline"] = float(counts.max() / total)
    results["diabetes"] = {
        **diabetes_audit,
        **diabetes_result,
        "raw_sha256": sha256_file(source_paths["diabetes"]),
        "source_file": source_paths["diabetes"].relative_to(ROOT).as_posix(),
    }
    _write_json(MANIFEST_ROOT / "diabetes" / "feature_schema.json", schemas["diabetes"])
    _write_json(MANIFEST_ROOT / "diabetes" / "split_metadata.json", results["diabetes"])

    raw_kidney = pd.read_csv(source_paths["kidney"])
    kidney, kidney_audit = prepare_kidney(raw_kidney)
    kidney_features = list(KIDNEY_NUMERIC_COLUMNS) + list(KIDNEY_CATEGORICAL_COLUMNS)
    kidney_audit_dir = MANIFEST_ROOT / "kidney"
    kidney_output_dir = PROCESSED_ROOT / "kidney"
    kidney_audit_dir.mkdir(parents=True, exist_ok=True)
    kidney_output_dir.mkdir(parents=True, exist_ok=True)
    kidney_groups = make_duplicate_group_ids(kidney, kidney_features)
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    dummy = np.zeros((len(kidney), 1), dtype=np.uint8)
    labels = kidney["target"].to_numpy()
    groups = kidney_groups.astype(str).to_numpy()
    held_out_folds = list(splitter.split(dummy, labels, groups))
    train_indices = np.asarray(held_out_folds[0][0])
    test_indices = np.asarray(held_out_folds[0][1])
    kidney_dev = kidney.iloc[train_indices].reset_index(drop=True)
    kidney_test = kidney.iloc[test_indices].reset_index(drop=True)
    dev_group_ids = kidney_groups.iloc[train_indices].reset_index(drop=True)
    test_group_ids = kidney_groups.iloc[test_indices].reset_index(drop=True)
    if set(dev_group_ids).intersection(set(test_group_ids)):
        raise RuntimeError("Kidney duplicate feature groups cross the held-out test split.")
    kidney_dev.loc[:, kidney_features + ["target"]].to_csv(
        kidney_output_dir / "train_development.csv", index=False
    )
    kidney_test.loc[:, kidney_features + ["target"]].to_csv(
        kidney_output_dir / "test.csv", index=False
    )
    row_manifest = pd.concat(
        [
            pd.DataFrame(
                {
                    "source_row_number": kidney_dev["source_row_number"],
                    "duplicate_group_id": dev_group_ids,
                    "split": "train_development",
                }
            ),
            pd.DataFrame(
                {
                    "source_row_number": kidney_test["source_row_number"],
                    "duplicate_group_id": test_group_ids,
                    "split": "test",
                }
            ),
        ],
        ignore_index=True,
    )
    row_manifest.to_csv(kidney_audit_dir / "rows.csv", index=False)
    cv_fold_rows = []
    cv_counts = {}
    cv_splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    cv_y = kidney_dev["target"].to_numpy()
    cv_groups = dev_group_ids.astype(str).to_numpy()
    for fold_index, (_, validation_indices) in enumerate(
        cv_splitter.split(np.zeros((len(kidney_dev), 1)), cv_y, cv_groups)
    ):
        for index in validation_indices:
            cv_fold_rows.append(
                {
                    "source_row_number": kidney_dev.iloc[index]["source_row_number"],
                    "fold": fold_index,
                    "role": "validation",
                }
            )
        cv_counts[str(fold_index)] = {
            "rows": int(len(validation_indices)),
            "target_counts": _distribution(kidney_dev.iloc[validation_indices]["target"]),
        }
    cv_folds = pd.DataFrame(cv_fold_rows)
    if cv_folds["source_row_number"].duplicated().any() or len(cv_folds) != len(kidney_dev):
        raise RuntimeError("Kidney cross-validation folds did not partition development data once.")
    cv_folds.to_csv(kidney_audit_dir / "cv_folds.csv", index=False)
    metadata_kidney = json.loads(
        (RAW_ROOT / "kidney" / "source_metadata.json").read_text(encoding="utf-8")
    )
    schemas["kidney"] = _kidney_schema(metadata_kidney, kidney)
    results["kidney"] = {
        **kidney_audit,
        "raw_sha256": sha256_file(source_paths["kidney"]),
        "source_file": source_paths["kidney"].relative_to(ROOT).as_posix(),
        "train_development_rows": int(len(kidney_dev)),
        "test_rows": int(len(kidney_test)),
        "row_counts": {
            "train_development": int(len(kidney_dev)),
            "test": int(len(kidney_test)),
        },
        "train_development_target_counts": _distribution(kidney_dev["target"]),
        "test_target_counts": _distribution(kidney_test["target"]),
        "duplicate_group_count": int(kidney_groups.nunique()),
        "duplicate_rows": int(kidney_groups.duplicated(keep=False).sum()),
        "cross_validation_folds": cv_counts,
        "train_feature_order": kidney_features,
        "target_column": "target",
        "test_policy": "Fixed stratified 20% holdout; untouched by future model selection.",
        "cross_validation_policy": "Stratified five-fold validation within the development subset.",
    }
    _write_json(MANIFEST_ROOT / "kidney" / "feature_schema.json", schemas["kidney"])
    _write_json(MANIFEST_ROOT / "kidney" / "split_metadata.json", results["kidney"])
    return results, schemas


def prepare_all() -> int:
    registry = load_registry()
    registry.pop("preparation_failures", None)
    failures: list[str] = []
    tabular_results: dict[str, Any] = {}
    schemas: dict[str, dict[str, Any]] = {}
    try:
        tabular_results, schemas = prepare_tabular()
        pool_smokes = _run_catboost_pool_smokes(schemas)
        for name, result in tabular_results.items():
            result["catboost_pool_smoke"] = pool_smokes[name]
    except Exception as error:
        failures.append(f"tabular preparation: {type(error).__name__}: {error}")
        print(
            f"Tabular preparation failed ({type(error).__name__}: {error}); "
            "brain preparation will continue."
        )

    brain_result = None
    try:
        brain_result = prepare_brisc(
            ROOT / "data" / "raw" / "brisc2025" / "kaggle_v6" / "brisc2025",
            MANIFEST_ROOT / "brain",
            ROOT / "data" / "qc",
            seed=SEED,
        )
    except Exception as error:
        failures.append(f"BRISC preparation: {type(error).__name__}: {error}")
        print(f"BRISC preparation failed ({type(error).__name__}: {error}).")

    for name, result in tabular_results.items():
        item = registry["datasets"][name]
        if name == "kidney":
            train_count = result.get("train_development_rows")
            validation_count = None
            test_count = result.get("test_rows")
        else:
            train_count = result.get("row_counts", {}).get("train")
            validation_count = result.get("row_counts", {}).get("validation")
            test_count = result.get("row_counts", {}).get("test")
        item.update(
            {
                "raw_sample_count": result.get("source_rows"),
                "cleaned_sample_count": result.get("cleaned_rows"),
                "removed_sample_count": result.get("removed_rows"),
                "task": schemas[name]["task"],
                "feature_schema_path": f"data/manifests/{name}/feature_schema.json",
                "train_sample_count": train_count,
                "validation_sample_count": validation_count,
                "test_sample_count": test_count,
                "target_counts": result.get("target_counts"),
                "preparation_audit_path": f"data/manifests/{name}/split_metadata.json",
                "status": "prepared",
            }
        )
        limitations = list(item.get("known_limitations") or [])
        if name == "cardiovascular":
            limitations.append("Kaggle dataset license is not declared by source metadata; raw data remains local.")
        if name == "diabetes":
            limitations.append("Cross-sectional self-reported target; source license must be rechecked before redistribution.")
        if name == "kidney":
            limitations.append("Only 400 source samples; no external validation and substantial missingness.")
        item["known_limitations"] = list(dict.fromkeys(limitations))

    if brain_result is not None:
        item = registry["datasets"]["brisc2025"]
        item.update(
            {
                "raw_sample_count": brain_result["classification_samples"],
                "cleaned_sample_count": brain_result["classification_prepared_split_counts"].get("train", {}).get("rows", 0)
                + brain_result["classification_prepared_split_counts"].get("validation", {}).get("rows", 0)
                + brain_result["classification_prepared_split_counts"].get("test", {}).get("rows", 0),
                "removed_sample_count": brain_result["contaminated_official_train_samples_excluded"],
                "task": "brain MRI classification and binary tumor segmentation",
                "feature_schema_path": "data/manifests/brain/image_preprocessing.json",
                "train_sample_count": brain_result["classification_prepared_split_counts"].get("train", {}).get("rows", 0),
                "validation_sample_count": brain_result["classification_prepared_split_counts"].get("validation", {}).get("rows", 0),
                "test_sample_count": brain_result["classification_prepared_split_counts"].get("test", {}).get("rows", 0),
                "segmentation_pair_count": brain_result["segmentation_pairs_verified"],
                "preparation_audit_path": "data/manifests/brain/brisc_audit.json",
                "status": "prepared",
            }
        )
        item["known_limitations"] = brain_result["limitations"]
    for line in failures:
        registry.setdefault("preparation_failures", []).append(line)
    _refresh_registry_from_audits(registry, clear_failures=not failures)
    registry["preparation_run_utc"] = utc_now()
    save_registry(registry)
    if tabular_results:
        print(
            json.dumps(
                {
                    "tabular": {
                        name: {
                            "cleaned": result.get("cleaned_rows"),
                            "splits": result.get("row_counts"),
                        }
                        for name, result in tabular_results.items()
                    }
                },
                indent=2,
            )
        )
    if brain_result:
        print(
            json.dumps(
                {
                    "brain": {
                        key: brain_result[key]
                        for key in (
                            "classification_samples",
                            "segmentation_pairs_verified",
                            "perceptual_pairs_reviewed_dhash_hamming_le_3",
                            "verified_near_duplicate_pairs_ssim_ge_0_98",
                            "official_train_test_duplicate_groups",
                            "contaminated_official_train_samples_excluded",
                        )
                    }
                },
                indent=2,
            )
        )
    return 1 if failures else 0


def prepare_brain_only() -> int:
    """Re-run the independent BRISC audit without rebuilding tabular splits."""
    registry = load_registry()
    result = prepare_brisc(
        ROOT / "data" / "raw" / "brisc2025" / "kaggle_v6" / "brisc2025",
        MANIFEST_ROOT / "brain",
        ROOT / "data" / "qc",
        seed=SEED,
    )
    item = registry["datasets"]["brisc2025"]
    item.update(
        {
            "raw_sample_count": result["classification_samples"],
            "cleaned_sample_count": sum(
                result["classification_prepared_split_counts"].get(split, {}).get("rows", 0)
                for split in ("train", "validation", "test")
            ),
            "removed_sample_count": result["contaminated_official_train_samples_excluded"],
            "task": "brain MRI classification and binary tumor segmentation",
            "feature_schema_path": "data/manifests/brain/image_preprocessing.json",
            "train_sample_count": result["classification_prepared_split_counts"].get("train", {}).get("rows", 0),
            "validation_sample_count": result["classification_prepared_split_counts"].get("validation", {}).get("rows", 0),
            "test_sample_count": result["classification_prepared_split_counts"].get("test", {}).get("rows", 0),
            "segmentation_pair_count": result["segmentation_pairs_verified"],
            "preparation_audit_path": "data/manifests/brain/brisc_audit.json",
            "known_limitations": result["limitations"],
            "status": "prepared",
        }
    )
    _refresh_registry_from_audits(registry, clear_failures=True)
    save_registry(registry)
    print(json.dumps({"brain": result}, indent=2, ensure_ascii=False))
    return 0


def _refresh_registry_from_audits(
    registry: dict[str, Any], clear_failures: bool = False
) -> None:
    """Synchronize aggregate registry metadata from verified local audit files."""
    audit_paths = {
        name: MANIFEST_ROOT / name / "split_metadata.json"
        for name in ("cardiovascular", "diabetes", "kidney")
    }
    for name, path in audit_paths.items():
        if not path.is_file():
            continue
        audit = json.loads(path.read_text(encoding="utf-8"))
        item = registry["datasets"][name]
        schema = json.loads(
            (MANIFEST_ROOT / name / "feature_schema.json").read_text(encoding="utf-8")
        )
        item.update(
            {
                "raw_sample_count": audit.get("source_rows"),
                "cleaned_sample_count": audit.get("cleaned_rows"),
                "removed_sample_count": audit.get("removed_rows"),
                "task": schema.get("task"),
                "feature_schema_path": f"data/manifests/{name}/feature_schema.json",
                "target_counts": audit.get("target_counts"),
                "preparation_audit_path": f"data/manifests/{name}/split_metadata.json",
                "status": "prepared",
            }
        )
        if item.get("source_type") == "kaggle":
            source_metadata_path = RAW_ROOT / name / "source_metadata.json"
            source_metadata = json.loads(source_metadata_path.read_text(encoding="utf-8"))
            item["source_sha256"] = source_metadata.get("archive_sha256")
        else:
            raw_path = ROOT / item["raw_location"]
            item["source_sha256"] = sha256_file(raw_path)
        if name == "kidney":
            item.update(
                {
                    "train_sample_count": audit.get("train_development_rows"),
                    "validation_sample_count": None,
                    "test_sample_count": audit.get("test_rows"),
                }
            )
        else:
            row_counts = audit.get("row_counts", {})
            item.update(
                {
                    "train_sample_count": row_counts.get("train"),
                    "validation_sample_count": row_counts.get("validation"),
                    "test_sample_count": row_counts.get("test"),
                }
            )
        if name == "diabetes":
            item["license_or_access_terms"] = (
                "UCI page points to the source dataset license; linked Kaggle source declares CC0 1.0. "
                "Verify terms for any redistribution of upstream CDC-derived data."
            )
        elif name == "kidney":
            item["license_or_access_terms"] = "UCI dataset page declares CC BY 4.0."
        item.pop("acquisition_error", None)
        limitations = [
            value for value in item.get("known_limitations", [])
            if not str(value).startswith("UCI metadata request failed")
            and not str(value).startswith("Kaggle source metadata does not declare")
        ]
        if name == "cardiovascular":
            limitations.append("Kaggle dataset license is not declared by source metadata; raw data remains local.")
        elif name == "diabetes":
            limitations.append("Cross-sectional self-reported target; not a confirmed type 2 diabetes diagnosis.")
        elif name == "kidney":
            limitations.append("Only 400 source samples; no external validation and substantial missingness.")
        item["known_limitations"] = list(dict.fromkeys(limitations))

    brain_path = MANIFEST_ROOT / "brain" / "brisc_audit.json"
    if brain_path.is_file():
        audit = json.loads(brain_path.read_text(encoding="utf-8"))
        item = registry["datasets"]["brisc2025"]
        prepared = audit.get("classification_prepared_split_counts", {})
        item.update(
            {
                "raw_sample_count": audit.get("classification_samples"),
                "cleaned_sample_count": sum(
                    prepared.get(split, {}).get("rows", 0)
                    for split in ("train", "validation", "test")
                ),
                "removed_sample_count": audit.get("contaminated_official_train_samples_excluded"),
                "task": "brain MRI classification and binary tumor segmentation",
                "feature_schema_path": "data/manifests/brain/image_preprocessing.json",
                "train_sample_count": prepared.get("train", {}).get("rows"),
                "validation_sample_count": prepared.get("validation", {}).get("rows"),
                "test_sample_count": prepared.get("test", {}).get("rows"),
                "segmentation_pair_count": audit.get("segmentation_pairs_verified"),
                "preparation_audit_path": "data/manifests/brain/brisc_audit.json",
                "known_limitations": audit.get("limitations", []),
                "status": "prepared",
            }
        )
    required_audits_exist = all(path.is_file() for path in audit_paths.values()) and brain_path.is_file()
    if clear_failures and required_audits_exist:
        registry.pop("preparation_failures", None)
    registry["preparation_run_utc"] = utc_now()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    acquire_parser = subparsers.add_parser("acquire", help="Download the pinned public sources.")
    acquire_parser.add_argument("--dataset", choices=sorted(DATASETS), action="append")
    subparsers.add_parser("prepare", help="Clean, split, and validate the acquired datasets.")
    subparsers.add_parser("prepare-brain", help="Re-run the independent BRISC audit and manifests.")
    subparsers.add_parser("refresh-registry", help="Refresh aggregate counts from local audits.")
    args = parser.parse_args()
    if args.command == "acquire":
        return acquire_all(args.dataset)
    if args.command == "prepare":
        return prepare_all()
    if args.command == "prepare-brain":
        return prepare_brain_only()
    if args.command == "refresh-registry":
        registry = load_registry()
        _refresh_registry_from_audits(registry, clear_failures=True)
        save_registry(registry)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
