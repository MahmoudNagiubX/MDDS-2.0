"""Leakage-aware development-fold feature ablation for diabetes and CKD.

This study never reads the held-out test rows. Candidate feature sets are
prespecified below; preprocessing and early stopping are fitted inside each
training fold. Aggregate results are written under ignored artifacts/.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import average_precision_score, roc_auc_score

from model_training.train_tabular_models import (
    ROOT,
    SEED,
    TASKS,
    _binary_targets,
    _load_frame,
    _load_schema,
    _model_frame,
    binary_metrics,
    select_sensitivity_threshold,
)


DIABETES_REMOVED_GROUPS = {
    "without_socioeconomic": {"Education", "Income"},
    "without_demographic_access": {"Education", "Income", "AnyHealthcare", "NoDocbcCost"},
    "compact_health_core": {
        "CholCheck", "Fruits", "Veggies", "HvyAlcoholConsump", "AnyHealthcare",
        "NoDocbcCost", "Education", "Income",
    },
}
KIDNEY_CANDIDATES = {
    "clinical_17": [
        "age", "bp", "bgr", "bu", "sc", "sod", "pot", "hemo", "pcv", "rc",
        "sg", "al", "su", "rbc", "pc", "htn", "dm",
    ],
    "compact_core_13": [
        "age", "bp", "bgr", "bu", "sc", "hemo", "pcv", "rc", "sg", "al",
        "rbc", "htn", "dm",
    ],
    "laboratory_core_8": ["bgr", "bu", "sc", "hemo", "pcv", "sg", "al", "rbc"],
}


def _pool(frame: pd.DataFrame, target: np.ndarray, features: list[str], categorical: list[str]) -> Pool:
    return Pool(
        frame.loc[:, features],
        label=target,
        cat_features=[name for name in categorical if name in features],
        feature_names=features,
    )


def _fit(task: str, x_train: pd.DataFrame, y_train: np.ndarray, x_valid: pd.DataFrame, y_valid: np.ndarray,
         features: list[str], categorical: list[str], fold: int) -> CatBoostClassifier:
    parameters = dict(TASKS[task]["config"])
    patience = int(parameters.pop("early_stopping_rounds"))
    parameters.update({
        "random_seed": SEED + fold,
        "task_type": "CPU",
        "thread_count": 4,
        "verbose": False,
        "allow_writing_files": False,
    })
    model = CatBoostClassifier(**parameters)
    model.fit(
        _pool(x_train, y_train, features, categorical),
        eval_set=_pool(x_valid, y_valid, features, categorical),
        early_stopping_rounds=patience,
        use_best_model=True,
        verbose=False,
    )
    if list(model.feature_names_) != features:
        raise RuntimeError(f"{task} fold {fold}: fitted feature order differs from candidate schema.")
    return model


def _metrics(y_true: np.ndarray, probability: np.ndarray, threshold: float = 0.5) -> dict[str, float]:
    tp = int(np.sum((probability >= threshold) & (y_true == 1)))
    tn = int(np.sum((probability < threshold) & (y_true == 0)))
    fp = int(np.sum((probability >= threshold) & (y_true == 0)))
    fn = int(np.sum((probability < threshold) & (y_true == 1)))
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    precision = tp / (tp + fp) if tp + fp else 0.0
    return {
        "threshold": float(threshold),
        "roc_auc": float(roc_auc_score(y_true, probability)),
        "average_precision": float(average_precision_score(y_true, probability)),
        "accuracy": float((tp + tn) / len(y_true)),
        "balanced_accuracy": float((recall + specificity) / 2),
        "precision_positive": float(precision),
        "sensitivity_recall_positive": float(recall),
        "specificity_negative_recall": float(specificity),
        "f1_positive": float(2 * precision * recall / (precision + recall)) if precision + recall else 0.0,
        "brier_score": float(np.mean(np.square(probability - y_true))),
    }


def _aggregate(folds: list[dict[str, Any]]) -> dict[str, Any]:
    metrics = [fold["metrics"] for fold in folds]
    output: dict[str, Any] = {}
    for name in metrics[0]:
        values = [row[name] for row in metrics]
        output[name] = {
            "mean": float(np.mean(values)),
            "std": float(np.std(values, ddof=1)),
            "fold_values": values,
        }
    return output


def _folds(task: str, frame: pd.DataFrame, y: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    if task == "diabetes":
        rows = pd.read_csv(ROOT / "data/manifests/diabetes/rows.csv")
        groups = rows.loc[rows["split"].eq("train"), "duplicate_group_id"].astype(str).to_numpy()
        if len(groups) != len(frame):
            raise RuntimeError("Diabetes grouped row manifest does not match the training CSV row count.")
        splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
        return list(splitter.split(np.zeros(len(frame)), y, groups))

    rows = pd.read_csv(
        ROOT / "data/manifests/kidney/rows.csv",
        dtype={"source_row_number": str},
    )
    rows = rows.loc[rows["split"].eq("train_development"), "source_row_number"].astype(str).tolist()
    fold_table = pd.read_csv(
        ROOT / "data/manifests/kidney/cv_folds.csv",
        dtype={"source_row_number": str},
    )
    fold_map = fold_table.set_index("source_row_number")["fold"].to_dict()
    if len(rows) != len(frame) or set(rows) != set(fold_map):
        raise RuntimeError("Kidney saved CV assignment does not match development rows.")
    assignment = np.asarray([int(fold_map[row]) for row in rows], dtype=np.int64)
    return [
        (np.flatnonzero(assignment != fold), np.flatnonzero(assignment == fold))
        for fold in range(5)
    ]


def _permutation_deltas(
    model: CatBoostClassifier,
    x_valid: pd.DataFrame,
    y_valid: np.ndarray,
    features: list[str],
    categorical: list[str],
    seed: int,
) -> dict[str, dict[str, float]]:
    baseline = model.predict_proba(_pool(x_valid, y_valid, features, categorical))[:, 1]
    baseline_auc = roc_auc_score(y_valid, baseline)
    baseline_ap = average_precision_score(y_valid, baseline)
    rng = np.random.default_rng(seed)
    result = {}
    for name in features:
        shuffled = x_valid.copy()
        shuffled.loc[:, name] = shuffled[name].to_numpy()[rng.permutation(len(shuffled))]
        changed = model.predict_proba(_pool(shuffled, y_valid, features, categorical))[:, 1]
        result[name] = {
            "roc_auc_drop": float(baseline_auc - roc_auc_score(y_valid, changed)),
            "average_precision_drop": float(baseline_ap - average_precision_score(y_valid, changed)),
        }
    return result


def _kidney_mask_study(
    candidate_name: str,
    features: list[str],
    selected_threshold: float,
    folds_by_candidate: dict[str, list[dict[str, Any]]],
    x: pd.DataFrame,
    y: np.ndarray,
    categorical: list[str],
) -> dict[str, Any]:
    candidate_folds = folds_by_candidate[candidate_name]
    levels = sorted({len(features), min(23, len(features)), min(22, len(features)), min(21, len(features)),
                     min(20, len(features)), min(19, len(features)), min(18, len(features)),
                     min(16, len(features)), min(14, len(features)),
                     min(13, len(features)), min(12, len(features)), min(11, len(features)),
                     min(10, len(features)), min(8, len(features)), min(6, len(features))}, reverse=True)
    replicates = 5
    scenario_results: dict[str, Any] = {}
    fold_indexes = candidate_folds

    for target_count in levels:
        replicate_metrics = []
        coverage_fractions = []
        for replicate in range(replicates):
            y_parts = []
            p_parts = []
            observed_counts = []
            for fold_index, fold_result in enumerate(fold_indexes):
                valid_indices = np.asarray(fold_result["valid_indices"], dtype=np.int64)
                x_valid = x.iloc[valid_indices].loc[:, features].copy()
                y_valid = y[valid_indices]
                source_presence = np.column_stack([
                    x_valid[name].ne("__MISSING__").to_numpy()
                    if name in categorical else x_valid[name].notna().to_numpy()
                    for name in features
                ])
                source_observed = source_presence.sum(axis=1)
                eligible = source_observed >= target_count
                coverage_fractions.extend(eligible.tolist())
                x_valid = x_valid.loc[eligible].reset_index(drop=True)
                y_valid = y_valid[eligible]
                if len(y_valid) == 0 or np.unique(y_valid).size < 2:
                    raise RuntimeError(
                        f"Kidney masked-input scenario with {target_count} observed fields "
                        f"does not retain both classes in fold {fold_index}."
                    )
                model = fold_result["model"]
                rng = np.random.default_rng(SEED + 1000 * target_count + 31 * replicate + fold_index)
                present_matrix = np.column_stack([
                    x_valid[name].ne("__MISSING__").to_numpy()
                    if name in categorical else x_valid[name].notna().to_numpy()
                    for name in features
                ])
                for row_index in range(len(x_valid)):
                    current = np.flatnonzero(present_matrix[row_index])
                    if len(current) > target_count:
                        dropped = rng.choice(current, size=len(current) - target_count, replace=False)
                        for feature_index in dropped:
                            feature_name = features[int(feature_index)]
                            x_valid.iat[row_index, int(feature_index)] = (
                                "__MISSING__" if feature_name in categorical else np.nan
                            )
                        present_matrix[row_index, dropped] = False
                observed = np.zeros(len(x_valid), dtype=np.int64)
                for name in features:
                    observed += (
                        x_valid[name].ne("__MISSING__").to_numpy()
                        if name in categorical else x_valid[name].notna().to_numpy()
                    )
                observed_counts.extend(observed.tolist())
                probability = model.predict_proba(_pool(x_valid, y_valid, features, categorical))[:, 1]
                y_parts.append(y_valid)
                p_parts.append(probability)
            all_targets = np.concatenate(y_parts)
            all_probabilities = np.concatenate(p_parts)
            metrics_05 = _metrics(all_targets, all_probabilities, 0.5)
            metrics_selected = _metrics(all_targets, all_probabilities, selected_threshold)
            replicate_metrics.append({
                "threshold_0_5": metrics_05,
                "model_threshold": metrics_selected,
                "observed_features_mean": float(np.mean(observed_counts)),
                "observed_features_min": int(np.min(observed_counts)),
                "observed_features_max": int(np.max(observed_counts)),
                "eligible_validation_rows": int(len(all_targets)),
                "eligible_row_fraction": float(np.mean(coverage_fractions)),
            })
        scenario_results[str(target_count)] = {
            "replicates": replicate_metrics,
            "mean": {
                metric_group: {
                    metric: float(np.mean([row[metric_group][metric] for row in replicate_metrics]))
                    for metric in replicate_metrics[0][metric_group]
                }
                for metric_group in ("threshold_0_5", "model_threshold")
            },
            "std": {
                metric_group: {
                    metric: float(np.std([row[metric_group][metric] for row in replicate_metrics], ddof=1))
                    for metric in replicate_metrics[0][metric_group]
                }
                for metric_group in ("threshold_0_5", "model_threshold")
            },
            "eligibility": {
                metric: float(np.mean([row[metric] for row in replicate_metrics]))
                for metric in ("observed_features_mean", "observed_features_min", "observed_features_max",
                               "eligible_validation_rows", "eligible_row_fraction")
            },
            "masking": "For validation rows that already have at least the requested number of source-observed fields, randomly hide observed fields to exactly that count; source-missing values stay missing. Rows below the count are excluded and reported as coverage.",
        }
    return {
        "candidate": candidate_name,
        "feature_count": len(features),
        "scenarios": scenario_results,
        "limitations": [
            "Artificial masking is MCAR-style and may not match clinical test-order patterns.",
            "The 400-record dataset is too small to establish external validity.",
        ],
    }


def run_task(task: str, permutation: bool = True) -> dict[str, Any]:
    schema = _load_schema(task)
    all_features = list(schema["feature_order"])
    categorical = list(schema.get("categorical_features", []))
    split = "train" if task == "diabetes" else "train_development"
    frame = _load_frame(task, split, schema)
    y = _binary_targets(task, frame["target"])
    x = _model_frame(frame, all_features, categorical)
    folds = _folds(task, frame, y)

    if task == "diabetes":
        candidates: dict[str, list[str]] = {"full_21": all_features}
        for name, removed in DIABETES_REMOVED_GROUPS.items():
            candidates[name] = [feature for feature in all_features if feature not in removed]
    else:
        candidates = {"full_24": all_features, **KIDNEY_CANDIDATES}

    results: dict[str, Any] = {
        "task": task,
        "split_used": split,
        "fold_count": len(folds),
        "fold_policy": "StratifiedGroupKFold, seed 42; no held-out test rows loaded.",
        "dataset_feature_order": all_features,
        "candidates": {},
        "permutation_importance": {},
    }
    fold_models_for_mask: dict[str, list[dict[str, Any]]] = {}

    for candidate_index, (candidate_name, features) in enumerate(candidates.items()):
        if not features or len(set(features)) != len(features) or not set(features).issubset(all_features):
            raise RuntimeError(f"Invalid feature candidate {task}/{candidate_name}.")
        fold_results = []
        importance_by_feature: dict[str, list[dict[str, float]]] = {feature: [] for feature in features}
        oof_probability = np.full(len(frame), np.nan, dtype=np.float64)
        for fold_index, (train_indices, valid_indices) in enumerate(folds):
            model = _fit(
                task,
                x.iloc[train_indices], y[train_indices],
                x.iloc[valid_indices], y[valid_indices],
                features, categorical, fold_index,
            )
            x_valid = x.iloc[valid_indices].loc[:, features]
            y_valid = y[valid_indices]
            probability = model.predict_proba(_pool(x_valid, y_valid, features, categorical))[:, 1]
            oof_probability[valid_indices] = probability
            fold_summary = {
                "fold": fold_index,
                "train_count": int(len(train_indices)),
                "validation_count": int(len(valid_indices)),
                "best_iteration": int(model.get_best_iteration()),
                "metrics": _metrics(y_valid, probability),
            }
            fold_results.append(fold_summary)
            if candidate_index == 0 and permutation:
                deltas = _permutation_deltas(
                    model, x_valid, y_valid, features, categorical, SEED + fold_index,
                )
                for name, values in deltas.items():
                    importance_by_feature[name].append(values)
            if task == "kidney" and candidate_name in {"full_24", "compact_core_13"}:
                fold_summary["valid_indices"] = valid_indices.tolist()
                fold_summary["model"] = model
            else:
                # Do not retain fitted models for all study candidates.
                del model
            print(f"{task} {candidate_name} fold {fold_index + 1}/{len(folds)}: "
                  f"AUC={fold_summary['metrics']['roc_auc']:.4f}, "
                  f"AP={fold_summary['metrics']['average_precision']:.4f}, "
                  f"best_iteration={fold_summary['best_iteration']}", flush=True)

        public_folds = [
            {key: value for key, value in fold.items() if key not in {"model", "valid_indices"}}
            for fold in fold_results
        ]
        results["candidates"][candidate_name] = {
            "features": features,
            "feature_count": len(features),
            "folds": public_folds,
            "fold_mean_std": _aggregate(public_folds),
        }
        if not np.isfinite(oof_probability).all():
            raise RuntimeError(f"{task}/{candidate_name}: CV predictions do not cover all development rows.")
        threshold_info = select_sensitivity_threshold(y, oof_probability, 0.80)
        results["candidates"][candidate_name]["development_oof"] = {
            "threshold_0_5": binary_metrics(y, oof_probability, 0.5),
            "selected_threshold": binary_metrics(y, oof_probability, threshold_info["threshold"]),
            "threshold_selection": threshold_info,
        }
        if task == "kidney" and candidate_name in {"full_24", "compact_core_13"}:
            fold_models_for_mask[candidate_name] = fold_results
        if candidate_index == 0 and permutation:
            results["permutation_importance"] = {
                feature: {
                    measure: {
                        "mean": float(np.mean([row[measure] for row in rows])),
                        "std": float(np.std([row[measure] for row in rows], ddof=1)),
                        "fold_values": [row[measure] for row in rows],
                    }
                    for measure in ("roc_auc_drop", "average_precision_drop")
                }
                for feature, rows in importance_by_feature.items()
            }

    if task == "kidney":
        baseline_metadata = json.loads((ROOT / "configs/model_selection_manifest.json").read_text(encoding="utf-8"))
        production_threshold = float(baseline_metadata["models"][TASKS[task]["model_id"]]["threshold_metadata"]["threshold"])
        results["masked_input_studies"] = {
            name: _kidney_mask_study(
                name,
                candidates[name],
                production_threshold if name == "full_24" else results["candidates"][name]["development_oof"]["threshold_selection"]["threshold"],
                fold_models_for_mask,
                x,
                y,
                categorical,
            )
            for name in ("full_24", "compact_core_13")
        }
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", nargs="+", choices=["diabetes", "kidney"], default=["diabetes", "kidney"])
    parser.add_argument("--worker-task", choices=["diabetes", "kidney"], help=argparse.SUPPRESS)
    parser.add_argument("--no-permutation", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    started = time.perf_counter()
    if args.worker_task:
        report = {
            "method": "Prespecified candidate ablation on development-only grouped stratified CV; fold model fitting and early stopping are isolated from each validation fold.",
            "seed": SEED,
            "candidate_definition": {
                "diabetes": {name: sorted(features) for name, features in DIABETES_REMOVED_GROUPS.items()},
                "kidney": {name: features for name, features in KIDNEY_CANDIDATES.items()},
            },
            "tasks": {
                args.worker_task: run_task(args.worker_task, permutation=not args.no_permutation)
            },
            "runtime_seconds": float(time.perf_counter() - started),
        }
    else:
        task_results: dict[str, Any] = {}
        # Native CatBoost allocations are released reliably at process exit;
        # isolate tasks so a long Diabetes sweep cannot starve CKD model fits.
        with tempfile.TemporaryDirectory(prefix="mdds-feature-study-") as temp_dir:
            for task in args.tasks:
                worker_output = Path(temp_dir) / f"{task}.json"
                command = [
                    sys.executable,
                    "-m",
                    "model_training.feature_ablation_study",
                    "--worker-task",
                    task,
                    "--output",
                    str(worker_output),
                ]
                if args.no_permutation:
                    command.append("--no-permutation")
                subprocess.run(command, cwd=ROOT, check=True)
                worker_report = json.loads(worker_output.read_text(encoding="utf-8"))
                task_results[task] = worker_report["tasks"][task]
        report = {
            "method": "Prespecified candidate ablation on development-only grouped stratified CV; fold model fitting and early stopping are isolated from each validation fold.",
            "seed": SEED,
            "candidate_definition": {
                "diabetes": {name: sorted(features) for name, features in DIABETES_REMOVED_GROUPS.items()},
                "kidney": {name: features for name, features in KIDNEY_CANDIDATES.items()},
            },
            "tasks": task_results,
            "runtime_seconds": float(time.perf_counter() - started),
        }
    output = args.output or ROOT / "artifacts" / "feature_optimization" / f"study-{int(time.time())}.json"
    output = output if output.is_absolute() else ROOT / output
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    try:
        display_path = output.relative_to(ROOT.resolve())
    except ValueError:
        display_path = output
    print(f"study report: {display_path}", flush=True)
    print(f"runtime_seconds: {report['runtime_seconds']:.1f}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
