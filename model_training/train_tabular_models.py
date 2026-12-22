"""Train the three locked CatBoost tabular models from Phase 03 splits."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from sklearn.calibration import calibration_curve
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_curve,
    roc_curve,
)

from model_training.training_utils import (
    ARTIFACT_ROOT,
    ROOT,
    SEED,
    binary_metrics,
    run_environment,
    seed_everything,
    select_sensitivity_threshold,
    sha256_file,
    utc_run_id,
    update_model_selection_manifest,
    write_json,
)


TASKS = {
    "cardiovascular": {
        "model_id": "cardiovascular_catboost",
        "model_filename": "heart_model.cbm",
        "processed_dir": "cardiovascular",
        "features_schema": "data/manifests/cardiovascular/feature_schema.json",
        "target": "cardio",
        "positive_label": 1,
        "config": {
            "iterations": 1500,
            "depth": 6,
            "learning_rate": 0.03,
            "l2_leaf_reg": 3,
            "loss_function": "Logloss",
            "eval_metric": "AUC",
            "early_stopping_rounds": 100,
        },
    },
    "diabetes": {
        "model_id": "diabetes_catboost",
        "model_filename": "diabetes_model.cbm",
        "processed_dir": "diabetes",
        "features_schema": "data/manifests/diabetes/feature_schema.json",
        "target": "target",
        "positive_label": 1,
        "config": {
            "iterations": 1500,
            "depth": 6,
            "learning_rate": 0.03,
            "l2_leaf_reg": 3,
            "loss_function": "Logloss",
            "eval_metric": "AUC",
            "auto_class_weights": "Balanced",
            "early_stopping_rounds": 100,
        },
    },
    "kidney": {
        "model_id": "kidney_catboost",
        "model_filename": "kidney_model.cbm",
        "processed_dir": "kidney",
        "features_schema": "data/manifests/kidney/feature_schema.json",
        "target": "target",
        "positive_label": "ckd",
        "config": {
            "iterations": 800,
            "depth": 4,
            "learning_rate": 0.03,
            "l2_leaf_reg": 5,
            "loss_function": "Logloss",
            "eval_metric": "AUC",
            "early_stopping_rounds": 80,
        },
    },
}

THREAD_COUNT = min(4, max(1, (os.cpu_count() or 2) - 1))


def _load_schema(task: str) -> dict[str, Any]:
    path = ROOT / TASKS[task]["features_schema"]
    schema = json.loads(path.read_text(encoding="utf-8"))
    if not schema.get("feature_order") or not schema.get("target", {}).get("name"):
        raise ValueError(f"Feature schema is incomplete: {path}")
    return schema


def _load_frame(task: str, split: str, schema: dict[str, Any]) -> pd.DataFrame:
    path = ROOT / "data" / "processed" / TASKS[task]["processed_dir"] / f"{split}.csv"
    frame = pd.read_csv(path)
    features = schema["feature_order"]
    target_column = TASKS[task]["target"]
    expected = features + [target_column]
    if list(frame.columns) != expected:
        raise ValueError(
            f"{path} columns do not match the saved schema. Expected {expected}, got {list(frame.columns)}."
        )
    if frame.isna().all(axis=0).any():
        raise ValueError(f"{path} contains a completely empty column.")
    if task != "kidney" and frame.isna().any().any():
        raise ValueError(f"Unexpected missing values in prepared {task} {split} split.")
    return frame


def _model_frame(frame: pd.DataFrame, features: list[str], categorical: list[str]) -> pd.DataFrame:
    result = frame.loc[:, features].copy()
    for column in categorical:
        result[column] = result[column].fillna("__MISSING__").astype(str)
    return result


def _pool(frame: pd.DataFrame, target: np.ndarray | pd.Series | None, features: list[str], categorical: list[str]) -> Pool:
    return Pool(
        data=frame.loc[:, features],
        label=target,
        cat_features=categorical,
        feature_names=features,
    )


def _new_model(task: str, iterations: int | None = None) -> CatBoostClassifier:
    parameters = dict(TASKS[task]["config"])
    parameters.pop("early_stopping_rounds", None)
    if iterations is not None:
        parameters["iterations"] = int(iterations)
    parameters.update(
        {
            "random_seed": SEED,
            "task_type": "CPU",
            "thread_count": THREAD_COUNT,
            "verbose": 100,
            "allow_writing_files": True,
        }
    )
    return CatBoostClassifier(**parameters)


def _binary_targets(task: str, values: pd.Series) -> np.ndarray:
    if task == "kidney":
        result = values.map({"notckd": 0, "ckd": 1})
        if result.isna().any():
            raise ValueError("Kidney target has an unrecognized class label.")
        return result.to_numpy(dtype=np.int64)
    result = pd.to_numeric(values, errors="raise").to_numpy(dtype=np.int64)
    if not set(np.unique(result)).issubset({0, 1}):
        raise ValueError(f"{task} target must be binary 0/1.")
    return result


def _plot_binary_evaluation(
    y_true: np.ndarray,
    probability: np.ndarray,
    threshold: float,
    output_dir: Path,
    title: str,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for current, suffix in ((0.5, "threshold_0_5"), (threshold, "selected_threshold")):
        matrix = confusion_matrix(y_true, probability >= current, labels=[0, 1])
        fig, axis = plt.subplots(figsize=(5, 4))
        image = axis.imshow(matrix, cmap="Blues")
        fig.colorbar(image, ax=axis)
        axis.set(xticks=[0, 1], yticks=[0, 1], xticklabels=["0", "1"], yticklabels=["0", "1"],
                 xlabel="Predicted label", ylabel="True label", title=f"{title} confusion matrix ({current:.3f})")
        for (row, column), value in np.ndenumerate(matrix):
            axis.text(column, row, str(value), ha="center", va="center")
        fig.tight_layout()
        fig.savefig(output_dir / f"confusion_{suffix}.png", dpi=150)
        plt.close(fig)

    if np.unique(y_true).size == 2:
        fpr, tpr, _ = roc_curve(y_true, probability)
        fig, axis = plt.subplots(figsize=(5, 4))
        axis.plot(fpr, tpr, label="Model")
        axis.plot([0, 1], [0, 1], "--", label="Chance")
        axis.set(xlabel="False positive rate", ylabel="Sensitivity", title=f"{title} ROC curve")
        axis.legend()
        fig.tight_layout()
        fig.savefig(output_dir / "roc_curve.png", dpi=150)
        plt.close(fig)

        precision, recall, _ = precision_recall_curve(y_true, probability)
        average_precision = average_precision_score(y_true, probability)
        fig, axis = plt.subplots(figsize=(5, 4))
        axis.plot(recall, precision, label=f"AP={average_precision:.3f}")
        axis.axhline(float(np.mean(y_true)), color="grey", linestyle="--", label="Positive prevalence")
        axis.set(xlabel="Recall", ylabel="Precision", title=f"{title} precision-recall curve")
        axis.legend()
        fig.tight_layout()
        fig.savefig(output_dir / "precision_recall_curve.png", dpi=150)
        plt.close(fig)

        fraction_positive, mean_probability = calibration_curve(
            y_true, probability, n_bins=10, strategy="uniform"
        )
        fig, axis = plt.subplots(figsize=(5, 4))
        axis.plot(mean_probability, fraction_positive, marker="o", label="Raw model probability")
        axis.plot([0, 1], [0, 1], "--", label="Ideal")
        axis.set(xlabel="Mean predicted probability", ylabel="Observed positive fraction", title=f"{title} calibration")
        axis.legend()
        fig.tight_layout()
        fig.savefig(output_dir / "calibration_curve.png", dpi=150)
        plt.close(fig)


def _plot_catboost_history(model: CatBoostClassifier, output_dir: Path, label: str) -> None:
    result = model.get_evals_result()
    metrics = sorted({metric for group in result.values() for metric in group})
    if not metrics:
        return
    fig, axes = plt.subplots(len(metrics), 1, figsize=(7, 3.4 * len(metrics)), squeeze=False)
    for axis, metric in zip(axes[:, 0], metrics):
        for group_name, group_metrics in result.items():
            if metric in group_metrics:
                axis.plot(group_metrics[metric], label=group_name)
        axis.set(xlabel="Iteration", ylabel=metric, title=f"{label} {metric}")
        axis.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "training_history.png", dpi=150)
    plt.close(fig)


def _prototype(frame: pd.DataFrame, features: list[str], categorical: list[str]) -> pd.DataFrame:
    """Create a synthetic median/mode feature prototype without copying a record."""
    values: dict[str, Any] = {}
    for column in features:
        series = frame[column]
        if column in categorical:
            modes = series.mode(dropna=False)
            values[column] = str(modes.iloc[0]) if len(modes) else "__MISSING__"
        else:
            numeric = pd.to_numeric(series, errors="coerce").dropna()
            values[column] = float(numeric.median()) if len(numeric) else np.nan
    return pd.DataFrame([[values[name] for name in features]], columns=features)


def _write_shap_explanations(
    model: CatBoostClassifier,
    task: str,
    train_features: pd.DataFrame,
    validation_features: pd.DataFrame,
    features: list[str],
    categorical: list[str],
    output_dir: Path,
) -> dict[str, Any]:
    validation_sample = validation_features.sample(
        n=min(256, len(validation_features)), random_state=SEED
    ).reset_index(drop=True)
    shap_values = np.asarray(
        model.get_feature_importance(
            data=_pool(validation_sample, None, features, categorical),
            type="ShapValues",
        ),
        dtype=np.float64,
    )
    if shap_values.shape != (len(validation_sample), len(features) + 1):
        raise RuntimeError(f"Unexpected CatBoost SHAP shape: {shap_values.shape}")
    means = np.abs(shap_values[:, :-1]).mean(axis=0)
    importance = sorted(
        ({"feature": name, "mean_absolute_raw_margin_contribution": float(value)}
         for name, value in zip(features, means)),
        key=lambda item: item["mean_absolute_raw_margin_contribution"],
        reverse=True,
    )

    synthetic = _prototype(train_features, features, categorical)
    synthetic = _model_frame(synthetic, features, categorical)
    local_values = np.asarray(
        model.get_feature_importance(
            data=_pool(synthetic, None, features, categorical), type="ShapValues"
        ),
        dtype=np.float64,
    )[0]
    raw_margin_value = np.asarray(
        model.predict(_pool(synthetic, None, features, categorical), prediction_type="RawFormulaVal")
    ).reshape(-1)[0]
    expected = float(local_values[-1])
    contributions = [
        {
            "feature": feature,
            "synthetic_feature_value": synthetic.iloc[0][feature],
            "signed_raw_margin_contribution": float(value),
            "direction": "raises positive-class log-odds" if value > 0 else "lowers positive-class log-odds" if value < 0 else "neutral",
        }
        for feature, value in zip(features, local_values[:-1])
    ]
    contributions.sort(key=lambda item: abs(item["signed_raw_margin_contribution"]), reverse=True)
    explanation = {
        "task": task,
        "method": "CatBoost native ShapValues",
        "global_sample": "fixed random sample of validation records; individual rows are not saved",
        "global_top_features": importance,
        "local_example": {
            "type": "synthetic training median/mode prototype; not a patient record",
            "output_scale": "raw CatBoost margin/log-odds, not probability",
            "expected_value_raw_margin": expected,
            "sum_feature_contributions_plus_expected": float(expected + local_values[:-1].sum()),
            "model_raw_margin": float(raw_margin_value),
            "feature_contributions": contributions,
        },
        "causal_claim": False,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "shap_explanations.json", explanation)

    top = importance[:20][::-1]
    fig, axis = plt.subplots(figsize=(8, max(4, len(top) * 0.28)))
    axis.barh([item["feature"] for item in top], [item["mean_absolute_raw_margin_contribution"] for item in top])
    axis.set(xlabel="Mean absolute SHAP contribution (raw margin)", title=f"{task} global feature importance")
    fig.tight_layout()
    fig.savefig(output_dir / "shap_global_importance.png", dpi=150)
    plt.close(fig)
    return {
        "method": "CatBoost native ShapValues",
        "global_top_features": importance[:10],
        "local_example_type": "synthetic training median/mode prototype",
        "output_scale": "raw margin/log-odds",
    }


def _load_complete(task: str, model_path: Path, metadata_path: Path, force: bool) -> bool:
    if force or not model_path.is_file() or not metadata_path.is_file():
        return False
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    return metadata.get("artifact_sha256") == sha256_file(model_path) and metadata.get("status") == "complete"


def _train_three_way(task: str, force: bool) -> dict[str, Any]:
    config = TASKS[task]
    schema = _load_schema(task)
    features = list(schema["feature_order"])
    categorical = list(schema.get("categorical_features", []))
    train_frame = _load_frame(task, "train", schema)
    validation_frame = _load_frame(task, "validation", schema)
    test_frame = _load_frame(task, "test", schema)
    y_train = _binary_targets(task, train_frame[config["target"]])
    y_validation = _binary_targets(task, validation_frame[config["target"]])
    y_test = _binary_targets(task, test_frame[config["target"]])
    x_train = _model_frame(train_frame, features, categorical)
    x_validation = _model_frame(validation_frame, features, categorical)
    x_test = _model_frame(test_frame, features, categorical)

    run_id = utc_run_id(f"phase04-{task}")
    run_dir = ARTIFACT_ROOT / "runs" / "phase04" / task
    model_dir = ARTIFACT_ROOT / "models" / task
    model_dir.mkdir(parents=True, exist_ok=True)
    run_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / config["model_filename"]
    metadata_path = run_dir / "model_metadata.json"
    if _load_complete(task, model_path, metadata_path, force):
        print(f"{task}: verified completed artifact exists; skipping retraining")
        return json.loads(metadata_path.read_text(encoding="utf-8"))

    parameters = dict(config["config"])
    parameters["thread_count"] = THREAD_COUNT
    parameters["random_seed"] = SEED
    parameters["task_type"] = "CPU"
    parameters["auto_class_weights"] = parameters.get("auto_class_weights")
    parameters = {key: value for key, value in parameters.items() if value is not None}
    write_json(run_dir / "training_config.json", {
        "task": task,
        "model_id": config["model_id"],
        "parameters": parameters,
        "thread_count": THREAD_COUNT,
        "random_seed": SEED,
        "selected_metric": "validation ROC-AUC with CatBoost early stopping",
        "threshold_rule": "highest validation-only threshold that reaches sensitivity >= 0.80",
    })

    started = time.perf_counter()
    model = _new_model(task)
    train_pool = _pool(x_train, y_train, features, categorical)
    validation_pool = _pool(x_validation, y_validation, features, categorical)
    model.fit(
        train_pool,
        eval_set=validation_pool,
        early_stopping_rounds=config["config"]["early_stopping_rounds"],
        use_best_model=True,
        verbose=100,
        save_snapshot=True,
        snapshot_file=str(run_dir / "training.snapshot"),
        snapshot_interval=600,
    )
    if list(model.feature_names_) != features:
        raise RuntimeError(f"{task}: CatBoost feature ordering changed unexpectedly.")

    validation_probability = model.predict_proba(validation_pool)[:, 1]
    threshold_info = select_sensitivity_threshold(y_validation, validation_probability, 0.80)
    threshold = threshold_info["threshold"]
    test_probability = model.predict_proba(_pool(x_test, y_test, features, categorical))[:, 1]
    test_metrics = {
        "threshold_0_5": binary_metrics(y_test, test_probability, 0.5),
        "selected_threshold": binary_metrics(y_test, test_probability, threshold),
    }
    validation_metrics = {
        "threshold_0_5": binary_metrics(y_validation, validation_probability, 0.5),
        "selected_threshold": binary_metrics(y_validation, validation_probability, threshold),
    }
    model.save_model(str(model_path), format="cbm")

    plots_dir = run_dir / "plots"
    _plot_binary_evaluation(y_test, test_probability, threshold, plots_dir / "test", f"{task} held-out test")
    _plot_catboost_history(model, plots_dir, task)
    shap_summary = _write_shap_explanations(
        model, task, x_train, x_validation, features, categorical, run_dir / "explanations"
    )

    dataset = json.loads((ROOT / "configs" / "dataset_manifest.json").read_text(encoding="utf-8"))["datasets"][task]
    split_paths = [ROOT / "data" / "processed" / config["processed_dir"] / f"{split}.csv" for split in ("train", "validation", "test")]
    elapsed = time.perf_counter() - started
    metadata = {
        "status": "complete",
        "run_id": run_id,
        "model_id": config["model_id"],
        "task": task,
        "architecture": "CatBoostClassifier",
        "artifact_path": model_path.relative_to(ROOT).as_posix(),
        "artifact_sha256": sha256_file(model_path),
        "artifact_bytes": model_path.stat().st_size,
        "dataset": {"name": dataset["name"], "source_version": dataset["source_version"], "source_sha256": dataset["source_sha256"]},
        "split_sha256": {path.stem: sha256_file(path) for path in split_paths},
        "feature_order": features,
        "categorical_features": categorical,
        "target": schema["target"],
        "positive_class": "1",
        "training_seed": SEED,
        "configuration": parameters,
        "best_iteration": int(model.get_best_iteration()) if model.get_best_iteration() is not None else int(model.tree_count_ - 1),
        "best_validation_metric": model.get_best_score().get("validation", {}),
        "validation_metrics": validation_metrics,
        "threshold_selection": threshold_info,
        "test_metrics": test_metrics,
        "explainability": shap_summary,
        "probability_status": "raw model probability; calibration measured but not fitted",
        "training_duration_seconds": float(elapsed),
        "runtime_dependencies": run_environment(),
        "limitations": dataset.get("known_limitations", []),
        "clinical_validity": "not established",
    }
    write_json(metadata_path, metadata)
    write_json(run_dir / "metrics.json", {
        "validation": validation_metrics,
        "test": test_metrics,
        "threshold_selection": threshold_info,
    })
    update_model_selection_manifest(config["model_id"], {
        "disease_module": task,
        "architecture": "CatBoostClassifier",
        "artifact_path": model_path.relative_to(ROOT).as_posix(),
        "artifact_sha256": metadata["artifact_sha256"],
        "artifact_bytes": metadata["artifact_bytes"],
        "input_schema": {"features": features, "categorical_features": categorical},
        "output_schema": {"classes": [0, 1], "positive_class": 1, "score": "raw model probability"},
        "dataset": metadata["dataset"],
        "split_sha256": metadata["split_sha256"],
        "training_seed": SEED,
        "training_run_id": run_id,
        "selected_checkpoint": {"best_iteration": metadata["best_iteration"], "validation_metric": metadata["best_validation_metric"]},
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "threshold_metadata": threshold_info,
        "runtime_dependencies": metadata["runtime_dependencies"],
        "limitations": metadata["limitations"],
        "deployment_readiness": "research artifact; requires integration and clinical review",
    })
    print(json.dumps({"task": task, "best_iteration": metadata["best_iteration"], "validation": validation_metrics["selected_threshold"], "test": test_metrics["selected_threshold"], "artifact": metadata["artifact_path"], "duration_seconds": round(elapsed, 1)}, indent=2))
    return metadata


def _train_kidney(force: bool) -> dict[str, Any]:
    task = "kidney"
    config = TASKS[task]
    schema = _load_schema(task)
    features = list(schema["feature_order"])
    categorical = list(schema.get("categorical_features", []))
    train_frame = _load_frame(task, "train_development", schema)
    test_frame = _load_frame(task, "test", schema)
    y_development = _binary_targets(task, train_frame["target"])
    y_test = _binary_targets(task, test_frame["target"])
    x_development = _model_frame(train_frame, features, categorical)
    x_test = _model_frame(test_frame, features, categorical)

    run_id = utc_run_id("phase04-kidney")
    run_dir = ARTIFACT_ROOT / "runs" / "phase04" / task
    model_dir = ARTIFACT_ROOT / "models" / task
    run_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / config["model_filename"]
    metadata_path = run_dir / "model_metadata.json"
    if _load_complete(task, model_path, metadata_path, force):
        print("kidney: verified completed artifact exists; skipping retraining")
        return json.loads(metadata_path.read_text(encoding="utf-8"))

    rows = pd.read_csv(ROOT / "data/manifests/kidney/rows.csv")
    rows = rows.loc[rows["split"].eq("train_development"), "source_row_number"].astype(str).tolist()
    if len(rows) != len(train_frame):
        raise ValueError("Kidney row manifest and development CSV do not align.")
    cv = pd.read_csv(ROOT / "data/manifests/kidney/cv_folds.csv", dtype={"source_row_number": str})
    fold_map = cv.set_index("source_row_number")["fold"].to_dict()
    if set(rows) != set(fold_map) or len(fold_map) != len(train_frame):
        raise ValueError("Kidney fixed CV manifest does not cover development rows exactly once.")
    fold_assignment = np.asarray([int(fold_map[row]) for row in rows], dtype=np.int64)
    if sorted(np.unique(fold_assignment).tolist()) != [0, 1, 2, 3, 4]:
        raise ValueError("Kidney CV must contain the five saved folds 0 through 4.")

    started = time.perf_counter()
    oof_probability = np.full(len(train_frame), np.nan, dtype=np.float64)
    fold_summaries = []
    fold_metrics_for_summary = []
    fold_iterations = []
    cv_dir = run_dir / "cv_folds"
    cv_dir.mkdir(parents=True, exist_ok=True)
    for fold in range(5):
        valid_indices = np.flatnonzero(fold_assignment == fold)
        train_indices = np.flatnonzero(fold_assignment != fold)
        prediction_path = cv_dir / f"fold_{fold}_oof.csv"
        fold_meta_path = cv_dir / f"fold_{fold}_metadata.json"
        if not force and prediction_path.is_file() and fold_meta_path.is_file():
            previous = json.loads(fold_meta_path.read_text(encoding="utf-8"))
            if previous.get("validation_source_ids_sha256") == hashlib_ids([rows[i] for i in valid_indices]):
                saved = pd.read_csv(prediction_path)
                if len(saved) == len(valid_indices):
                    oof_probability[valid_indices] = saved["probability"].to_numpy(dtype=float)
                    fold_summaries.append(previous)
                    fold_metrics_for_summary.append(previous["metrics_threshold_0_5"])
                    fold_iterations.append(int(previous["best_iteration"] + 1))
                    print(f"kidney CV fold {fold}: reused verified OOF checkpoint")
                    continue

        y_train = y_development[train_indices]
        y_valid = y_development[valid_indices]
        x_train = x_development.iloc[train_indices]
        x_valid = x_development.iloc[valid_indices]
        model = _new_model(task)
        model.fit(
            _pool(x_train, y_train, features, categorical),
            eval_set=_pool(x_valid, y_valid, features, categorical),
            early_stopping_rounds=config["config"]["early_stopping_rounds"],
            use_best_model=True,
            verbose=False,
            save_snapshot=True,
            snapshot_file=str(cv_dir / f"fold_{fold}.snapshot"),
            snapshot_interval=60,
        )
        probability = model.predict_proba(_pool(x_valid, y_valid, features, categorical))[:, 1]
        oof_probability[valid_indices] = probability
        metrics = binary_metrics(y_valid, probability, 0.5)
        iteration_count = int(model.get_best_iteration()) if model.get_best_iteration() is not None else int(model.tree_count_ - 1)
        fold_iterations.append(iteration_count + 1)
        fold_metrics_for_summary.append(metrics)
        fold_summary = {
            "fold": fold,
            "train_count": int(len(train_indices)),
            "validation_count": int(len(valid_indices)),
            "best_iteration": iteration_count,
            "metrics_threshold_0_5": metrics,
            "validation_source_ids_sha256": hashlib_ids([rows[i] for i in valid_indices]),
        }
        fold_summaries.append(fold_summary)
        pd.DataFrame({"source_row_number": [rows[i] for i in valid_indices], "target": y_valid, "probability": probability}).to_csv(prediction_path, index=False)
        write_json(fold_meta_path, fold_summary)
        print(f"kidney CV fold {fold}/4: best_iteration={iteration_count}, AUC={metrics['roc_auc']:.4f}, sensitivity@0.5={metrics['sensitivity_recall_positive']:.3f}")

    if not np.isfinite(oof_probability).all():
        raise RuntimeError("Kidney OOF predictions do not cover every development record.")
    threshold_info = select_sensitivity_threshold(y_development, oof_probability, 0.80)
    oof_metrics = {
        "threshold_0_5": binary_metrics(y_development, oof_probability, 0.5),
        "selected_threshold": binary_metrics(y_development, oof_probability, threshold_info["threshold"]),
    }
    mean_fold_metrics: dict[str, Any] = {}
    for metric in ("accuracy", "balanced_accuracy", "precision_positive", "sensitivity_recall_positive", "specificity_negative_recall", "f1_positive", "roc_auc", "average_precision"):
        values = [item[metric] for item in fold_metrics_for_summary if item.get(metric) is not None]
        mean_fold_metrics[metric] = {"mean": float(np.mean(values)), "std": float(np.std(values, ddof=1)) if len(values) > 1 else 0.0}
    selected_iterations = max(1, int(round(statistics.median(fold_iterations))))
    write_json(run_dir / "training_config.json", {
        "task": task,
        "configuration": {**config["config"], "thread_count": THREAD_COUNT, "random_seed": SEED},
        "cross_validation": "fixed five-fold stratified CV in development subset; every row is validation once",
        "selected_final_iteration_count": selected_iterations,
        "iteration_selection": "median of five fold best iteration counts",
        "threshold_rule": "highest development OOF threshold reaching sensitivity >= 0.80",
    })
    final_model = _new_model(task, iterations=selected_iterations)
    final_model.fit(_pool(x_development, y_development, features, categorical), verbose=False)
    if list(final_model.feature_names_) != features:
        raise RuntimeError("Kidney CatBoost feature ordering changed unexpectedly.")
    test_probability = final_model.predict_proba(_pool(x_test, y_test, features, categorical))[:, 1]
    test_metrics = {
        "threshold_0_5": binary_metrics(y_test, test_probability, 0.5),
        "selected_threshold": binary_metrics(y_test, test_probability, threshold_info["threshold"]),
    }
    final_model.save_model(str(model_path), format="cbm")

    plots_dir = run_dir / "plots"
    _plot_binary_evaluation(y_test, test_probability, threshold_info["threshold"], plots_dir / "test", "kidney held-out test")
    _plot_binary_evaluation(y_development, oof_probability, threshold_info["threshold"], plots_dir / "oof", "kidney out-of-fold development")
    fig, axis = plt.subplots(figsize=(7, 4))
    axis.bar([f"Fold {item['fold']}" for item in fold_summaries], [item["metrics_threshold_0_5"]["roc_auc"] for item in fold_summaries])
    axis.set(ylabel="ROC-AUC", title="Kidney fixed-fold validation ROC-AUC")
    fig.tight_layout()
    fig.savefig(plots_dir / "cv_auc_by_fold.png", dpi=150)
    plt.close(fig)
    shap_summary = _write_shap_explanations(
        final_model, task, x_development, x_development, features, categorical, run_dir / "explanations"
    )

    dataset = json.loads((ROOT / "configs" / "dataset_manifest.json").read_text(encoding="utf-8"))["datasets"][task]
    elapsed = time.perf_counter() - started
    metadata = {
        "status": "complete",
        "run_id": run_id,
        "model_id": config["model_id"],
        "task": task,
        "architecture": "CatBoostClassifier",
        "artifact_path": model_path.relative_to(ROOT).as_posix(),
        "artifact_sha256": sha256_file(model_path),
        "artifact_bytes": model_path.stat().st_size,
        "dataset": {"name": dataset["name"], "source_version": dataset["source_version"], "source_sha256": dataset["source_sha256"]},
        "split_sha256": {
            "train_development": sha256_file(ROOT / "data/processed/kidney/train_development.csv"),
            "test": sha256_file(ROOT / "data/processed/kidney/test.csv"),
            "cv_folds": sha256_file(ROOT / "data/manifests/kidney/cv_folds.csv"),
        },
        "feature_order": features,
        "categorical_features": categorical,
        "target": schema["target"],
        "positive_class": "ckd",
        "training_seed": SEED,
        "configuration": {**config["config"], "selected_final_iterations": selected_iterations, "thread_count": THREAD_COUNT},
        "cross_validation": {"folds": fold_summaries, "mean_and_std_threshold_0_5": mean_fold_metrics, "out_of_fold_metrics": oof_metrics},
        "threshold_selection": threshold_info,
        "test_metrics": test_metrics,
        "explainability": shap_summary,
        "probability_status": "raw model probability; calibration measured but not fitted",
        "training_duration_seconds": float(elapsed),
        "runtime_dependencies": run_environment(),
        "limitations": dataset.get("known_limitations", []) + ["Only 80 held-out test records; confidence intervals are wide."],
        "clinical_validity": "not established",
    }
    write_json(metadata_path, metadata)
    write_json(run_dir / "metrics.json", {
        "cross_validation_fold_mean_std_threshold_0_5": mean_fold_metrics,
        "development_oof": oof_metrics,
        "test": test_metrics,
        "threshold_selection": threshold_info,
    })
    update_model_selection_manifest(config["model_id"], {
        "disease_module": task,
        "architecture": "CatBoostClassifier",
        "artifact_path": model_path.relative_to(ROOT).as_posix(),
        "artifact_sha256": metadata["artifact_sha256"],
        "artifact_bytes": metadata["artifact_bytes"],
        "input_schema": {"features": features, "categorical_features": categorical},
        "output_schema": {"classes": ["notckd", "ckd"], "positive_class": "ckd", "score": "raw model probability"},
        "dataset": metadata["dataset"],
        "split_sha256": metadata["split_sha256"],
        "training_seed": SEED,
        "training_run_id": run_id,
        "selected_checkpoint": {"iterations": selected_iterations, "selection": "median of fold best iteration counts"},
        "validation_metrics": {"fold_mean_std": mean_fold_metrics, "out_of_fold": oof_metrics},
        "test_metrics": test_metrics,
        "threshold_metadata": threshold_info,
        "runtime_dependencies": metadata["runtime_dependencies"],
        "limitations": metadata["limitations"],
        "deployment_readiness": "research artifact; requires integration and clinical review",
    })
    print(json.dumps({"task": task, "fold_mean_std": mean_fold_metrics, "oof": oof_metrics, "held_out_test": test_metrics, "selected_iterations": selected_iterations, "artifact": metadata["artifact_path"], "duration_seconds": round(elapsed, 1)}, indent=2))
    return metadata


def hashlib_ids(values: list[str]) -> str:
    import hashlib

    return hashlib.sha256("\n".join(values).encode("utf-8")).hexdigest()


def train(task: str, force: bool = False) -> dict[str, Any]:
    seed_everything(SEED)
    if task == "kidney":
        return _train_kidney(force)
    return _train_three_way(task, force)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=["all", *TASKS], default="all")
    parser.add_argument("--force", action="store_true", help="Re-run a task despite a verified completed artifact.")
    args = parser.parse_args()
    selected = list(TASKS) if args.task == "all" else [args.task]
    for task in selected:
        train(task, force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
