# Phase 04 — Tabular Model Training Report

## Result

Three CatBoostClassifier models were trained on the prepared Phase 03 splits with seed 42. The test split was not used for early stopping or threshold selection. All models and SHAP outputs are local under `artifacts/` and are excluded from Git.

| Task | Training input | Selected model | Validation selection |
|---|---:|---|---|
| Cardiovascular | 49,065 rows | CatBoost, 1,057 trees | Validation AUC 0.7976; threshold 0.3737 for sensitivity target 0.80 |
| Diabetes and prediabetes | 180,708 rows | CatBoost, 467 trees; balanced class weights | Validation AUC 0.8319; threshold 0.4909 for sensitivity target 0.80 |
| Chronic kidney disease | 320 development rows | CatBoost, 19 trees | Median of five development-fold best tree counts; OOF threshold 0.5837 |

The architectures and preprocessing contracts were kept as selected in the master plan. Cardiovascular age is in years; BMI and pulse pressure are derived from the verified units. The diabetes label remains the UCI composite “prediabetes or diabetes” target. Kidney numeric missing values remain NaN, and categorical missing values use `__MISSING__`.

## Test Results

### Cardiovascular

The target is the source’s cross-sectional recorded presence/absence label. This model does not estimate five- or ten-year prospective risk.

| Threshold | Accuracy | Balanced accuracy | Precision | Sensitivity | Specificity | F1 | ROC-AUC | Average precision | Brier |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.5000 | 0.7414 | 0.7408 | 0.7593 | 0.6966 | 0.7851 | 0.7266 | 0.8046 | 0.7842 | 0.1787 |
| 0.3737, validation-selected | 0.7184 | 0.7195 | 0.6821 | 0.8036 | 0.6355 | 0.7379 | 0.8046 | 0.7842 | 0.1787 |

The selected threshold is the highest validation threshold that reaches sensitivity ≥0.80. It increases test sensitivity at the expected cost of specificity. The model’s ROC-AUC is 0.8046; this is a dataset classification result, not a calibrated clinical risk estimate.

### Diabetes and Prediabetes Screening

Positive prevalence is 13.93%; the majority-negative accuracy baseline is 86.07%. Balanced class weights were used only during training. The weighted model scores are not calibrated probabilities.

| Threshold | Accuracy | Balanced accuracy | Positive precision | Sensitivity | Specificity | Positive F1 | ROC-AUC | Average precision | Brier |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.5000 | 0.7275 | 0.7577 | 0.3118 | 0.7994 | 0.7160 | 0.4486 | 0.8341 | 0.4425 | 0.1718 |
| 0.4909, validation-selected | 0.7209 | 0.7571 | 0.3072 | 0.8071 | 0.7070 | 0.4450 | 0.8341 | 0.4425 | 0.1718 |

Average precision is above the 0.1393 positive-prevalence reference, while accuracy is below the majority-class baseline. The operating threshold favors positive-case sensitivity; it does not establish diabetes or predict clinical outcomes.

### Chronic Kidney Disease

The 320 development records were evaluated with the fixed five-fold split. Best CatBoost iterations were 41, 51, 18, 2, and 5 (CatBoost’s zero-based index); the final model used 19 trees, the median best tree count. The 80-record test set stayed out of CV selection.

Development CV at threshold 0.50, mean ± standard deviation:

| Accuracy | Balanced accuracy | Precision | Sensitivity | Specificity | F1 | ROC-AUC | Average precision |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.9781 ± 0.0086 | 0.9716 ± 0.0160 | 0.9715 ± 0.0192 | 0.9953 ± 0.0104 | 0.9478 ± 0.0391 | 0.9831 ± 0.0063 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 |

Out-of-fold AUC was 0.9942 and average precision was 0.9963. The OOF threshold selected for sensitivity ≥0.80 was 0.5837. On the untouched 80-record test set, that threshold gave accuracy 0.9875, sensitivity 0.9783, specificity 1.0000, F1 0.9890, AUC 1.0000, and average precision 1.0000. The test confusion matrix was `[[34, 0], [1, 45]]` in label order `[notckd, ckd]`.

The test set is very small: the Wilson 95% intervals are 0.9325–0.9978 for accuracy, 0.8866–0.9962 for sensitivity, and 0.8985–1.0000 for specificity. The high scores do not establish clinical generalization; the dataset has only 400 records, substantial missingness, and no external validation. Test ECE was 0.2014, so its model scores should not be presented as calibrated probabilities.

## Explainability

CatBoost native SHAP values were generated from a fixed validation sample without saving its individual rows. Global top features by mean absolute raw-margin contribution were:

| Task | Top three features |
|---|---|
| Cardiovascular | `ap_hi` (0.7105), `age_years` (0.2907), `cholesterol` (0.2634) |
| Diabetes | `GenHlth` (0.6457), `Age` (0.5254), `BMI` (0.5059) |
| Kidney | `hemo` (0.3448), `pcv` (0.3097), `rbc` (0.2778) |

Synthetic median/mode local examples and global contribution data are in each task’s `artifacts/runs/phase04/<task>/explanations/` folder. Contributions are in raw CatBoost margin/log-odds space, not probability space. They describe model behavior, not causal medical relationships.

## Artifacts and Reproduction

| Task | Artifact | Bytes | SHA-256 |
|---|---|---:|---|
| Cardiovascular | `artifacts/models/cardiovascular/heart_model.cbm` | 1,243,496 | `7c0c0281c4dc84a5614778b4cc36d0d681ed3e96ddb474336968f8e283d8e336` |
| Diabetes | `artifacts/models/diabetes/diabetes_model.cbm` | 560,952 | `0dcdaa3ea7fcdf6939a3a11f08c663304454016bc108e1ca20d4b779dc36e577` |
| Kidney | `artifacts/models/kidney/kidney_model.cbm` | 14,540 | `7383062a13beb2149fea92241a8e2d7c38ab19501d4c653a205abeeadace890d` |

Training ran on CPU with CatBoost 1.2.10, seed 42, and the Phase 03 feature schemas. Wall times were 183.3 s, 37.7 s, and 45.9 s respectively. Run metrics, thresholds, plots, SHAP data, schema hashes, and configurations are under `artifacts/runs/phase04/`.

```powershell
.\.venv-training\Scripts\python.exe -u -m model_training.train_tabular_models --task cardiovascular
.\.venv-training\Scripts\python.exe -u -m model_training.train_tabular_models --task diabetes
.\.venv-training\Scripts\python.exe -u -m model_training.train_tabular_models --task kidney
```

## Limitations

- Cardiovascular source metadata does not declare a redistribution license; raw data remain local.
- Diabetes is a self-reported cross-sectional screening target combining prediabetes and diabetes.
- Kidney metrics are uncertain because the complete source has only 400 records and no external validation.
- None of these models is clinically validated, and SHAP does not establish causality.
