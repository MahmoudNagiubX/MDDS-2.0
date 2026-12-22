"""Retrain selected Diabetes and CKD schemas without overwriting frozen baselines.

The first invocation trains versioned candidate artifacts and evaluates each
only once on its existing held-out test set. A separate --promote invocation
updates the runtime manifest only after all predefined acceptance checks pass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier

from model_training.train_tabular_models import (
    ROOT,
    SEED,
    TASKS,
    _binary_targets,
    _load_frame,
    _load_schema,
    _model_frame,
    _pool,
    binary_metrics,
    select_sensitivity_threshold,
)


FEATURE_SELECTION_PATH = ROOT / "configs" / "feature_selection_manifest.json"
MODEL_MANIFEST_PATH = ROOT / "configs" / "model_selection_manifest.json"
RUN_ROOT = ROOT / "artifacts" / "runs" / "feature_optimization"
ARTIFACT_ROOT = ROOT / "artifacts" / "models"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _config() -> dict[str, Any]:
    return json.loads(FEATURE_SELECTION_PATH.read_text(encoding="utf-8"))


def _selected_schema(task: str) -> tuple[list[str], list[str], int]:
    model_id = TASKS[task]["model_id"]
    item = _config()["models"][model_id]
    schema = _load_schema(task)
    features = list(item["feature_order"])
    if not features or len(features) != len(set(features)):
        raise RuntimeError(f"The configured {task} feature selection is empty or duplicated.")
    if not set(features).issubset(schema["feature_order"]):
        raise RuntimeError(f"The configured {task} features do not match the source schema.")
    categorical = [name for name in schema.get("categorical_features", []) if name in features]
    if item.get("categorical_features", categorical) != categorical:
        raise RuntimeError(f"The configured {task} categorical feature order differs from the source schema.")
    minimum = int(item.get("minimum_observed_features", len(features)))
    if not 1 <= minimum <= len(features):
        raise RuntimeError(f"The configured {task} completeness threshold is invalid.")
    return features, categorical, minimum


def _new_model(task: str, iterations: int | None = None) -> CatBoostClassifier:
    parameters = dict(TASKS[task]["config"])
    parameters.pop("early_stopping_rounds", None)
    if iterations is not None:
        parameters["iterations"] = int(iterations)
    parameters.update({
        "random_seed": SEED,
        "task_type": "CPU",
        "thread_count": min(4, max(1, (os.cpu_count() or 2) - 1)),
        "verbose": False,
        "allow_writing_files": False,
    })
    return CatBoostClassifier(**parameters)


def _load_baseline(model_id: str, manifest: dict[str, Any]) -> tuple[CatBoostClassifier, dict[str, Any]]:
    metadata = manifest["models"][model_id]
    path = ROOT / metadata["artifact_path"]
    if not path.is_file() or _sha256(path) != metadata.get("artifact_sha256"):
        raise RuntimeError(f"Frozen baseline artifact is missing or has a checksum mismatch: {model_id}.")
    model = CatBoostClassifier()
    model.load_model(str(path))
    expected_features = list(metadata["input_schema"]["features"])
    if list(model.feature_names_ or []) != expected_features:
        raise RuntimeError(f"Frozen baseline feature order differs from its manifest: {model_id}.")
    return model, metadata


def _metrics_pair(y: np.ndarray, probability: np.ndarray, threshold: float) -> dict[str, Any]:
    return {
        "threshold_0_5": binary_metrics(y, probability, 0.5),
        "selected_threshold": binary_metrics(y, probability, threshold),
    }


def _score(model: CatBoostClassifier, frame: pd.DataFrame, target: np.ndarray,
           features: list[str], categorical: list[str]) -> np.ndarray:
    pool = _pool(frame, target, features, categorical)
    if list(model.feature_names_ or []) != features:
        raise RuntimeError("Candidate model feature order does not match the inference schema.")
    classes = [item.item() if hasattr(item, "item") else item for item in model.classes_]
    if classes != [0, 1]:
        raise RuntimeError(f"Expected binary class order [0, 1], received {classes}.")
    return model.predict_proba(pool)[:, 1]


def _candidate_path(task: str, run_id: str) -> Path:
    filename = f"{task}_model_feature_reduced_{run_id}.cbm"
    return ARTIFACT_ROOT / task / filename


def _train_diabetes(run_id: str, manifest: dict[str, Any]) -> dict[str, Any]:
    task = "diabetes"
    model_id = TASKS[task]["model_id"]
    features, categorical, minimum = _selected_schema(task)
    schema = _load_schema(task)
    full_features = list(schema["feature_order"])
    full_categorical = list(schema["categorical_features"])
    baseline, baseline_metadata = _load_baseline(model_id, manifest)

    train = _load_frame(task, "train", schema)
    validation = _load_frame(task, "validation", schema)
    y_train = _binary_targets(task, train["target"])
    y_validation = _binary_targets(task, validation["target"])
    x_train_full = _model_frame(train, full_features, full_categorical)
    x_validation_full = _model_frame(validation, full_features, full_categorical)
    x_train = x_train_full.loc[:, features]
    x_validation = x_validation_full.loc[:, features]
    started = time.perf_counter()
    model = _new_model(task)
    model.fit(
        _pool(x_train, y_train, features, categorical),
        eval_set=_pool(x_validation, y_validation, features, categorical),
        early_stopping_rounds=TASKS[task]["config"]["early_stopping_rounds"],
        use_best_model=True,
        verbose=False,
    )
    best_iteration = int(model.get_best_iteration()) if model.get_best_iteration() is not None else int(model.tree_count_ - 1)
    validation_probability = _score(model, x_validation, y_validation, features, categorical)
    threshold = select_sensitivity_threshold(y_validation, validation_probability, 0.80)

    # The held-out test is intentionally loaded only after the candidate and threshold are fixed.
    test = _load_frame(task, "test", schema)
    y_test = _binary_targets(task, test["target"])
    x_test_full = _model_frame(test, full_features, full_categorical)
    x_test = x_test_full.loc[:, features]
    baseline_probability = _score(baseline, x_test_full, y_test, full_features, full_categorical)
    candidate_probability = _score(model, x_test, y_test, features, categorical)
    baseline_threshold = float(baseline_metadata["threshold_metadata"]["threshold"])
    baseline_test = _metrics_pair(y_test, baseline_probability, baseline_threshold)
    candidate_test = _metrics_pair(y_test, candidate_probability, float(threshold["threshold"]))

    artifact_path = _candidate_path(task, run_id)
    if artifact_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing candidate artifact: {artifact_path}.")
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    model.save_model(str(artifact_path), format="cbm")
    duration = float(time.perf_counter() - started)
    relative_artifact = artifact_path.relative_to(ROOT).as_posix()
    return {
        "task": task,
        "model_id": model_id,
        "run_id": run_id,
        "dataset": baseline_metadata["dataset"],
        "split_sha256": {
            split: _sha256(ROOT / "data" / "processed" / "diabetes" / f"{split}.csv")
            for split in ("train", "validation", "test")
        },
        "baseline": {
            "artifact_path": baseline_metadata["artifact_path"],
            "artifact_sha256": baseline_metadata["artifact_sha256"],
            "features": full_features,
            "feature_count": len(full_features),
            "threshold": baseline_threshold,
            "test_metrics": baseline_test,
        },
        "candidate": {
            "artifact_path": relative_artifact,
            "artifact_sha256": _sha256(artifact_path),
            "artifact_bytes": artifact_path.stat().st_size,
            "features": features,
            "feature_count": len(features),
            "categorical_features": categorical,
            "minimum_observed_features": minimum,
            "best_iteration": best_iteration,
            "threshold_selection": threshold,
            "validation_metrics": _metrics_pair(y_validation, validation_probability, float(threshold["threshold"])),
            "test_metrics": candidate_test,
            "probability_status": "raw model probability; not calibrated",
            "training_duration_seconds": duration,
        },
        "test_comparison": _compare(task, baseline_test, candidate_test),
        "test_loaded_after_selection": True,
    }


def _kidney_folds(frame: pd.DataFrame) -> list[tuple[np.ndarray, np.ndarray]]:
    rows = pd.read_csv(
        ROOT / "data/manifests/kidney/rows.csv",
        dtype={"source_row_number": str},
    )
    rows = rows.loc[rows["split"].eq("train_development"), "source_row_number"].astype(str).tolist()
    cv = pd.read_csv(
        ROOT / "data/manifests/kidney/cv_folds.csv",
        dtype={"source_row_number": str},
    )
    mapping = cv.set_index("source_row_number")["fold"].to_dict()
    if len(rows) != len(frame) or set(rows) != set(mapping):
        raise RuntimeError("Kidney fixed CV assignment does not align with the development split.")
    fold_values = np.asarray([int(mapping[row]) for row in rows], dtype=np.int64)
    return [
        (np.flatnonzero(fold_values != fold), np.flatnonzero(fold_values == fold))
        for fold in range(5)
    ]


def _train_kidney(run_id: str, manifest: dict[str, Any]) -> dict[str, Any]:
    task = "kidney"
    model_id = TASKS[task]["model_id"]
    features, categorical, minimum = _selected_schema(task)
    schema = _load_schema(task)
    full_features = list(schema["feature_order"])
    full_categorical = list(schema["categorical_features"])
    baseline, baseline_metadata = _load_baseline(model_id, manifest)
    development = _load_frame(task, "train_development", schema)
    y_development = _binary_targets(task, development["target"])
    x_full = _model_frame(development, full_features, full_categorical)
    x_selected = x_full.loc[:, features]
    folds = _kidney_folds(development)
    oof_probability = np.full(len(development), np.nan, dtype=np.float64)
    fold_summaries: list[dict[str, Any]] = []
    fold_iterations: list[int] = []
    started = time.perf_counter()

    for fold_index, (train_indices, valid_indices) in enumerate(folds):
        y_train = y_development[train_indices]
        y_valid = y_development[valid_indices]
        model = _new_model(task)
        model.fit(
            _pool(x_selected.iloc[train_indices], y_train, features, categorical),
            eval_set=_pool(x_selected.iloc[valid_indices], y_valid, features, categorical),
            early_stopping_rounds=TASKS[task]["config"]["early_stopping_rounds"],
            use_best_model=True,
            verbose=False,
        )
        probability = _score(model, x_selected.iloc[valid_indices], y_valid, features, categorical)
        oof_probability[valid_indices] = probability
        best_iteration = int(model.get_best_iteration()) if model.get_best_iteration() is not None else int(model.tree_count_ - 1)
        fold_iterations.append(best_iteration + 1)
        fold_summaries.append({
            "fold": fold_index,
            "train_count": int(len(train_indices)),
            "validation_count": int(len(valid_indices)),
            "best_iteration": best_iteration,
            "metrics_threshold_0_5": binary_metrics(y_valid, probability, 0.5),
        })
        print(f"kidney selected CV fold {fold_index + 1}/5 complete", flush=True)

    if not np.isfinite(oof_probability).all():
        raise RuntimeError("Kidney selected-model OOF predictions do not cover the development subset.")
    threshold = select_sensitivity_threshold(y_development, oof_probability, 0.80)
    selected_iterations = max(1, int(round(statistics.median(fold_iterations))))
    model = _new_model(task, iterations=selected_iterations)
    model.fit(_pool(x_selected, y_development, features, categorical), verbose=False)
    if list(model.feature_names_ or []) != features:
        raise RuntimeError("Kidney final model feature order differs from the selected schema.")

    # The held-out test is intentionally loaded only after OOF threshold and iteration selection.
    test = _load_frame(task, "test", schema)
    y_test = _binary_targets(task, test["target"])
    x_test_full = _model_frame(test, full_features, full_categorical)
    x_test = x_test_full.loc[:, features]
    baseline_probability = _score(baseline, x_test_full, y_test, full_features, full_categorical)
    candidate_probability = _score(model, x_test, y_test, features, categorical)
    baseline_threshold = float(baseline_metadata["threshold_metadata"]["threshold"])
    baseline_test = _metrics_pair(y_test, baseline_probability, baseline_threshold)
    candidate_test = _metrics_pair(y_test, candidate_probability, float(threshold["threshold"]))

    artifact_path = _candidate_path(task, run_id)
    if artifact_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing candidate artifact: {artifact_path}.")
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    model.save_model(str(artifact_path), format="cbm")
    duration = float(time.perf_counter() - started)
    relative_artifact = artifact_path.relative_to(ROOT).as_posix()
    fold_metric_names = ["accuracy", "balanced_accuracy", "precision_positive", "sensitivity_recall_positive",
                         "specificity_negative_recall", "f1_positive", "roc_auc", "average_precision"]
    mean_std = {
        name: {
            "mean": float(np.mean([fold["metrics_threshold_0_5"][name] for fold in fold_summaries])),
            "std": float(np.std([fold["metrics_threshold_0_5"][name] for fold in fold_summaries], ddof=1)),
        }
        for name in fold_metric_names
    }
    return {
        "task": task,
        "model_id": model_id,
        "run_id": run_id,
        "dataset": baseline_metadata["dataset"],
        "split_sha256": {
            "train_development": _sha256(ROOT / "data/processed/kidney/train_development.csv"),
            "test": _sha256(ROOT / "data/processed/kidney/test.csv"),
            "cv_folds": _sha256(ROOT / "data/manifests/kidney/cv_folds.csv"),
        },
        "baseline": {
            "artifact_path": baseline_metadata["artifact_path"],
            "artifact_sha256": baseline_metadata["artifact_sha256"],
            "features": full_features,
            "feature_count": len(full_features),
            "threshold": baseline_threshold,
            "test_metrics": baseline_test,
        },
        "candidate": {
            "artifact_path": relative_artifact,
            "artifact_sha256": _sha256(artifact_path),
            "artifact_bytes": artifact_path.stat().st_size,
            "features": features,
            "feature_count": len(features),
            "categorical_features": categorical,
            "minimum_observed_features": minimum,
            "selected_iterations": selected_iterations,
            "fold_best_iterations": fold_iterations,
            "threshold_selection": threshold,
            "cross_validation": {
                "folds": fold_summaries,
                "mean_std_threshold_0_5": mean_std,
                "out_of_fold_threshold_0_5": binary_metrics(y_development, oof_probability, 0.5),
                "out_of_fold_selected_threshold": binary_metrics(y_development, oof_probability, threshold["threshold"]),
            },
            "test_metrics": candidate_test,
            "probability_status": "raw model probability; not calibrated",
            "training_duration_seconds": duration,
        },
        "test_comparison": _compare(task, baseline_test, candidate_test),
        "test_loaded_after_selection": True,
    }


def _compare(task: str, baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    base = baseline["threshold_0_5"]
    reduced = candidate["threshold_0_5"]
    deltas = {
        name: float(reduced[name] - base[name])
        for name in (
            "roc_auc", "average_precision", "balanced_accuracy", "sensitivity_recall_positive",
            "specificity_negative_recall", "f1_positive", "brier_score_raw_model_probability",
        )
    }
    margins = {
        "roc_auc": -0.01 if task == "diabetes" else -0.03,
        "average_precision": -0.01 if task == "diabetes" else -0.03,
        "balanced_accuracy": -0.02 if task == "diabetes" else -0.05,
        "sensitivity_recall_positive": -0.02 if task == "diabetes" else -0.04,
        "specificity_negative_recall": -0.02 if task == "diabetes" else -0.05,
        "brier_score_raw_model_probability": 0.01 if task == "diabetes" else 0.05,
    }
    checks = {
        name: bool(delta >= margin) if "brier" not in name else bool(delta <= margin)
        for name, delta in deltas.items()
        if name in margins
        for margin in [margins[name]]
    }
    return {
        "metric_deltas_candidate_minus_baseline_at_0_5": deltas,
        "predeclared_acceptance_margins": margins,
        "checks": checks,
        "passed": all(checks.values()),
        "note": "One-time final holdout comparison after feature selection was locked using development folds; thresholds were selected without test labels.",
    }


def train_task(task: str) -> Path:
    if task not in {"diabetes", "kidney"}:
        raise ValueError("Only diabetes and kidney candidate training is supported.")
    run_id = datetime.now(timezone.utc).strftime("feature-reduced-%Y%m%dT%H%M%SZ")
    manifest = json.loads(MODEL_MANIFEST_PATH.read_text(encoding="utf-8"))
    result = _train_diabetes(run_id, manifest) if task == "diabetes" else _train_kidney(run_id, manifest)
    run_dir = RUN_ROOT / run_id
    output_path = run_dir / f"{task}-final-comparison.json"
    result["run_directory"] = run_dir.relative_to(ROOT).as_posix()
    _write_json(output_path, result)
    print(json.dumps({
        "task": task,
        "report": output_path.relative_to(ROOT).as_posix(),
        "candidate_artifact": result["candidate"]["artifact_path"],
        "candidate_sha256": result["candidate"]["artifact_sha256"],
        "test_comparison_passed": result["test_comparison"]["passed"],
        "test_deltas": result["test_comparison"]["metric_deltas_candidate_minus_baseline_at_0_5"],
    }, indent=2), flush=True)
    return output_path


def promote(reports: list[Path], kidney_minimum: int | None = None) -> None:
    if not reports:
        raise ValueError("Provide final comparison reports for promotion.")
    reports = [report if report.is_absolute() else ROOT / report for report in reports]
    reports = [report.resolve() for report in reports]
    manifest = json.loads(MODEL_MANIFEST_PATH.read_text(encoding="utf-8"))
    selection = _config()
    replacements: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for report_path in reports:
        result = json.loads(report_path.read_text(encoding="utf-8"))
        if result.get("task") not in {"diabetes", "kidney"} or not result.get("test_loaded_after_selection"):
            raise RuntimeError(f"Invalid or incomplete feature reduction report: {report_path}.")
        if not result["test_comparison"].get("passed"):
            raise RuntimeError(f"Held-out acceptance check failed for {result['task']}; model was not promoted.")
        candidate = result["candidate"]
        artifact = ROOT / candidate["artifact_path"]
        if not artifact.is_file() or artifact.stat().st_size != candidate["artifact_bytes"] or _sha256(artifact) != candidate["artifact_sha256"]:
            raise RuntimeError(f"Candidate artifact verification failed for {result['task']}.")
        model_id = result["model_id"]
        old = manifest["models"][model_id]
        updated = dict(old)
        updated.update({
            "artifact_path": candidate["artifact_path"],
            "artifact_sha256": candidate["artifact_sha256"],
            "artifact_bytes": candidate["artifact_bytes"],
            "input_schema": {
                "features": candidate["features"],
                "categorical_features": candidate["categorical_features"],
                **({"minimum_observed_features": candidate["minimum_observed_features"]} if result["task"] == "kidney" else {}),
            },
            "dataset": result["dataset"],
            "split_sha256": result["split_sha256"],
            "training_seed": SEED,
            "training_run_id": result["run_id"],
            "selected_checkpoint": (
                {"best_iteration": candidate["best_iteration"], "selection": "validation ROC-AUC with early stopping"}
                if result["task"] == "diabetes"
                else {"iterations": candidate["selected_iterations"], "selection": "median of five development fold best iterations"}
            ),
            "test_metrics": candidate["test_metrics"],
            "threshold_metadata": candidate["threshold_selection"],
            "feature_selection": {
                "selected_feature_count": candidate["feature_count"],
                "baseline_feature_count": result["baseline"]["feature_count"],
                "test_comparison_passed": True,
                "report_path": report_path.relative_to(ROOT).as_posix(),
            },
            "deployment_readiness": "research artifact; requires external and clinical review",
        })
        if result["task"] == "diabetes":
            updated["validation_metrics"] = candidate["validation_metrics"]
        else:
            cv = candidate["cross_validation"]
            updated["validation_metrics"] = {
                "fold_mean_std": cv["mean_std_threshold_0_5"],
                "out_of_fold": {
                    "threshold_0_5": cv["out_of_fold_threshold_0_5"],
                    "selected_threshold": cv["out_of_fold_selected_threshold"],
                },
            }
        replacements.append((old, updated))

    kidney_id = TASKS["kidney"]["model_id"]
    kidney_features, _kidney_categorical, configured_minimum = _selected_schema("kidney")
    kidney_metadata = manifest["models"][kidney_id]
    if kidney_features != list(kidney_metadata["input_schema"]["features"]):
        raise RuntimeError("Kidney policy update must preserve the active checkpoint's exact 24-feature order.")
    minimum = configured_minimum if kidney_minimum is None else int(kidney_minimum)
    if minimum != configured_minimum:
        raise RuntimeError("The requested kidney minimum does not match the audited feature-selection manifest.")
    if not 1 <= minimum <= len(kidney_features):
        raise RuntimeError("The requested kidney minimum is outside the active model schema.")

    # Only write after every report, score gate, checksum, and preserved kidney schema passes.
    for report_path in reports:
        result = json.loads(report_path.read_text(encoding="utf-8"))
        model_id = result["model_id"]
        updated = next(value for old, value in replacements if old is manifest["models"][model_id])
        manifest["models"][model_id] = updated
    kidney_updated = dict(kidney_metadata)
    kidney_input_schema = dict(kidney_metadata["input_schema"])
    kidney_input_schema["minimum_observed_features"] = minimum
    kidney_updated["input_schema"] = kidney_input_schema
    manifest["models"][kidney_id] = kidney_updated
    manifest["updated_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    MODEL_MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    selection["selection_status"] = "Diabetes 13-feature artifact promoted; Kidney 24-feature baseline retained with 22-of-24 minimum"
    selection["held_out_reports"] = [report.relative_to(ROOT).as_posix() for report in reports]
    _write_json(FEATURE_SELECTION_PATH, selection)
    print("Promoted candidate schemas:", ", ".join(json.loads(p.read_text(encoding="utf-8"))["task"] for p in reports))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=["diabetes", "kidney"])
    parser.add_argument("--promote", action="store_true")
    parser.add_argument("--reports", nargs="+", type=Path)
    parser.add_argument("--kidney-minimum", type=int)
    args = parser.parse_args()
    if args.promote:
        promote(args.reports or [], kidney_minimum=args.kidney_minimum)
        return 0
    if not args.task:
        parser.error("--task is required unless --promote is used.")
    train_task(args.task)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
