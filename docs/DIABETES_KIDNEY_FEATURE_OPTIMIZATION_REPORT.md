# Diabetes and Kidney Feature Optimization Report

**Branch:** `feature/diabetes-kidney-feature-optimization`

**Baseline HEAD:** `c840d6f16e242677beb74d2bb3cadbca45cbbd82`

**Scope:** Diabetes and CKD feature selection, model artifacts, input contracts, and assessment forms.

## Decision summary

| Model | Before | Final | Decision |
|---|---:|---:|---|
| Diabetes survey classifier | 21 required inputs | 13 required inputs | Promote the 13-feature model. Eight features were removed after grouped CV and one predeclared holdout comparison passed. |
| CKD classifier | 24 inputs, minimum 12 observed | 24 optional inputs, minimum 22 observed | Keep the original 24-feature checkpoint. Reject the 13-feature candidate because its held-out Brier score deteriorated materially. Use the development-only missingness study to replace the arbitrary 12-input gate with a conservative 22-input gate. |

The Diabetes fields were reduced by 8/21 (38%). The Kidney form still exposes all 24 fields; this audit did not establish that removing any of them was safe. Class and target mappings, the Kidney threshold, and cardiovascular/MRI behavior were preserved. Since the Diabetes checkpoint changed, its operating threshold was reselected on validation only (`0.4908574` to `0.4899683`) to keep the existing 0.80 sensitivity selection rule.

## Dataset and pipeline audit

### Diabetes

- Local prepared dataset: 253,680 rows, 21 features, no missing values. The official [UCI CDC Diabetes Health Indicators record](https://archive.ics.uci.edu/dataset/891/cdc%2Bdiabetes%2Bhealth%2Bindicators) reports 253,680 instances, 21 features, and no missing values.
- Target mapping is `0 = no diabetes`, `1 = prediabetes or diabetes`; it is a self-reported survey label, not a confirmed diagnosis. Age is an ordered source band, not age in years.
- The original selected checkpoint used all 21 fields. The reduced candidate retained the same CatBoost family, existing preprocessing, class order `[0, 1]`, and positive class `1`.
- No direct target-copy or target-derived input was identified. Duplicate feature rows were grouped within the development folds. Feature selection and threshold selection used development/validation data; the held-out test was loaded only after the 13-feature candidate and threshold were locked.
- The full dataset has no missing values, so every retained Diabetes input remains mandatory. No blank value is silently imputed.

### Kidney

- Local prepared dataset: 400 rows, 24 features, with a 320-row development subset and an 80-row held-out test. The official [UCI Chronic Kidney Disease record](https://archive.ics.uci.edu/dataset/336/chronic%2Bkidney%2Bdisease) reports 400 instances, 24 features, and missing values.
- The source class mapping is `notckd` / `ckd`; inference maps `ckd` to the positive class. Numeric missing values remain NaN and categorical missing values use the trained `__MISSING__` category. Zero is preserved as a recorded value.
- No duplicate feature rows were found in the local cleaned 400-row data. There is no verified patient identifier, so the 400 records do not support claims about patient-level external generalization.
- All 24 fields are individually optional because the trained CatBoost pipeline accepts the source missingness representation. The global acceptance rule is at least 22 observed fields; no missing value is replaced with a fabricated negative, zero, or median.

## Feature selection methods

- Diabetes candidate evaluation used five `StratifiedGroupKFold` folds over the development training data, grouped by duplicate-feature rows. The final test set was not used for candidate selection.
- Kidney candidate evaluation used the saved five-fold assignment over the 320 development rows. The fold models and preprocessing were fit on each fold's training subset. Kidney artificial-missingness checks used five random masking replicates per observed-feature level and reported the fraction of source rows eligible for each level.
- Candidate selection compared ROC-AUC, average precision, balanced accuracy, sensitivity, specificity, and Brier score. Permutation contribution below is mean held-out-fold ROC-AUC drop (`baseline AUC - shuffled-feature AUC`) with fold standard deviation. It is descriptive evidence only; no field was removed from the Kidney model based on a small permutation score.
- Diabetes final acceptance margins were fixed before the one-time test comparison: maximum allowed drops of 0.01 ROC-AUC, 0.01 average precision, 0.02 balanced accuracy, 0.02 sensitivity, and 0.02 specificity; maximum Brier increase 0.01.

### Diabetes feature inventory

Missingness was 0% for each of the original 21 source features. “Required” means retained and required by the selected 13-feature inference schema. “Removable” means excluded from both the selected artifact and the inference contract after the reduced group candidate passed the stated comparisons; it does not mean the feature had zero contribution.

| Feature | Missing | CV permutation ΔROC-AUC | Final decision |
|---|---:|---:|---|
| `HighBP` | 0% | 0.0169 ± 0.0013 | Required |
| `HighChol` | 0% | 0.0116 ± 0.0008 | Required |
| `CholCheck` | 0% | 0.0043 ± 0.0005 | Removable after group ablation |
| `BMI` | 0% | 0.0374 ± 0.0013 | Required |
| `Smoker` | 0% | 0.0003 ± 0.0001 | Required |
| `Stroke` | 0% | 0.0005 ± 0.0001 | Required |
| `HeartDiseaseorAttack` | 0% | 0.0016 ± 0.0002 | Required |
| `PhysActivity` | 0% | 0.0001 ± 0.0001 | Required |
| `Fruits` | 0% | 0.0001 ± 0.0000 | Removable after group ablation |
| `Veggies` | 0% | 0.0002 ± 0.0001 | Removable after group ablation |
| `HvyAlcoholConsump` | 0% | 0.0039 ± 0.0005 | Removable after group ablation |
| `AnyHealthcare` | 0% | 0.0001 ± 0.0000 | Removable after group ablation |
| `NoDocbcCost` | 0% | 0.0000 ± 0.0001 | Removable after group ablation |
| `GenHlth` | 0% | 0.0506 ± 0.0028 | Required |
| `MentHlth` | 0% | 0.0008 ± 0.0002 | Required |
| `PhysHlth` | 0% | 0.0004 ± 0.0001 | Required |
| `DiffWalk` | 0% | 0.0007 ± 0.0004 | Required |
| `Sex` | 0% | 0.0031 ± 0.0006 | Required |
| `Age` | 0% | 0.0317 ± 0.0008 | Required |
| `Education` | 0% | 0.0004 ± 0.0002 | Removable after group ablation |
| `Income` | 0% | 0.0031 ± 0.0005 | Removable after group ablation |

The removed feature set is `CholCheck`, `Fruits`, `Veggies`, `HvyAlcoholConsump`, `AnyHealthcare`, `NoDocbcCost`, `Education`, and `Income`. Their removal was supported by candidate-level evaluation, not by interpreting permutation importance as causation. The removed set includes features with measurable individual permutation contribution; the grouped candidate test shows the combined result stayed within the acceptance margins.

### Kidney feature inventory

Missing counts below are from all 400 source records. Every field remains in the model and API schema. Every field is individually optional under the 22-of-24 global gate.

| Feature | Missing / rate | CV permutation ΔROC-AUC | Final decision |
|---|---:|---:|---|
| `age` | 9 / 2.25% | 0.0000 ± 0.0000 | Optional, retained |
| `bp` | 12 / 3.00% | 0.0000 ± 0.0000 | Optional, retained |
| `bgr` | 44 / 11.00% | 0.0018 ± 0.0007 | Optional, retained |
| `bu` | 19 / 4.75% | 0.0004 ± 0.0006 | Optional, retained |
| `sc` | 17 / 4.25% | 0.0015 ± 0.0020 | Optional, retained |
| `sod` | 87 / 21.75% | 0.0006 ± 0.0013 | Optional, retained |
| `pot` | 88 / 22.00% | 0.0000 ± 0.0000 | Optional, retained |
| `hemo` | 52 / 13.00% | 0.0149 ± 0.0206 | Optional, retained |
| `pcv` | 71 / 17.75% | 0.0039 ± 0.0063 | Optional, retained |
| `wc` | 106 / 26.50% | 0.0002 ± 0.0005 | Optional, retained |
| `rc` | 131 / 32.75% | 0.0013 ± 0.0013 | Optional, retained |
| `sg` | 47 / 11.75% | 0.0039 ± 0.0047 | Optional, retained |
| `al` | 46 / 11.50% | 0.0016 ± 0.0036 | Optional, retained |
| `su` | 49 / 12.25% | 0.0000 ± 0.0000 | Optional, retained |
| `rbc` | 152 / 38.00% | 0.0049 ± 0.0067 | Optional, retained |
| `pc` | 65 / 16.25% | 0.0002 ± 0.0005 | Optional, retained |
| `pcc` | 4 / 1.00% | 0.0000 ± 0.0000 | Optional, retained |
| `ba` | 4 / 1.00% | 0.0000 ± 0.0000 | Optional, retained |
| `htn` | 2 / 0.50% | 0.0002 ± 0.0005 | Optional, retained |
| `dm` | 2 / 0.50% | 0.0025 ± 0.0050 | Optional, retained |
| `cad` | 2 / 0.50% | 0.0000 ± 0.0000 | Optional, retained |
| `appet` | 1 / 0.25% | 0.0000 ± 0.0000 | Optional, retained |
| `pe` | 1 / 0.25% | 0.0000 ± 0.0000 | Optional, retained |
| `ane` | 1 / 0.25% | 0.0000 ± 0.0000 | Optional, retained |

Permutation means are small relative to their fold variability for many Kidney inputs, and the dataset is small. These results are not a sound basis for deleting a field.

## Candidate results

### Diabetes development CV

Five-fold development-only grouped CV; values are mean (fold SD). The threshold used for these tabular classification metrics was 0.5.

| Candidate | Features | ROC-AUC | Average precision | Balanced accuracy | Sensitivity | Specificity | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| Full | 21 | 0.8300 (0.0013) | 0.4348 (0.0040) | 0.7515 (0.0010) | 0.7923 (0.0018) | 0.7108 (0.0034) | 0.1744 (0.0010) |
| Remove education and income | 19 | 0.8287 (0.0013) | 0.4322 (0.0045) | 0.7512 (0.0013) | 0.7934 (0.0020) | 0.7089 (0.0036) | 0.1755 (0.0009) |
| Remove demographic/access group | 17 | 0.8286 (0.0013) | 0.4319 (0.0037) | 0.7509 (0.0013) | 0.7930 (0.0017) | 0.7087 (0.0034) | 0.1755 (0.0008) |
| Compact health core | 13 | 0.8257 (0.0016) | 0.4274 (0.0039) | 0.7489 (0.0008) | 0.7916 (0.0027) | 0.7062 (0.0031) | 0.1770 (0.0008) |

### Diabetes one-time held-out comparison

The comparison below uses a shared 0.5 cutoff to compare model outputs without conflating the cutoff. The selected production cutoff was computed on validation only (`0.4899683316`, target sensitivity 0.80; validation sensitivity 0.80008). The new model score remains an uncalibrated raw model probability.

| Model | ROC-AUC | Average precision | Balanced accuracy | Sensitivity | Specificity | Brier |
|---|---:|---:|---:|---:|---:|---:|
| Original, 21 features | 0.8341 | 0.4425 | 0.7577 | 0.7994 | 0.7160 | 0.1718 |
| Candidate, 13 features | 0.8297 | 0.4379 | 0.7510 | 0.7909 | 0.7110 | 0.1739 |
| Candidate minus baseline | -0.0044 | -0.0046 | -0.0067 | -0.0085 | -0.0049 | +0.0021 |

All deltas remained within the margins fixed before the comparison. The candidate was promoted with 405 best iteration, seed 42, and the new validation-selected threshold. The original checkpoint remains locally available as rollback.

### Kidney development CV and candidate rejection

Five-fold CV results on the 320-row development set; values are mean (fold SD). The small sample and perfect fold AUCs are a caution, not evidence of clinical generalization.

| Candidate | Features | ROC-AUC | Average precision | Balanced accuracy | Sensitivity | Specificity | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| Full | 24 | 1.0000 (0.0000) | 1.0000 (0.0000) | 0.9808 (0.0049) | 0.9955 (0.0102) | 0.9662 (0.0194) | 0.0867 (0.0808) |
| Clinical | 17 | 1.0000 (0.0000) | 1.0000 (0.0000) | 0.9870 (0.0085) | 0.9903 (0.0133) | 0.9838 (0.0225) | 0.0853 (0.0599) |
| Compact | 13 | 1.0000 (0.0000) | 1.0000 (0.0000) | 0.9831 (0.0208) | 0.9953 (0.0104) | 0.9709 (0.0443) | 0.0924 (0.0796) |
| Laboratory core | 8 | 1.0000 (0.0000) | 1.0000 (0.0000) | 0.9715 (0.0219) | 0.9909 (0.0203) | 0.9522 (0.0508) | 0.0785 (0.0662) |

The 13-feature candidate was trained and compared once after its development-fold selection. On the 80-row held-out set at a shared 0.5 cutoff, the baseline had AUC 1.0000, AP 1.0000, balanced accuracy 0.9891, sensitivity 0.9783, specificity 1.0000, and Brier 0.0452. The 13-feature candidate had AUC 1.0000, AP 1.0000, balanced accuracy 0.9783, sensitivity 0.9565, specificity 1.0000, and Brier 0.1481. Its Brier score worsened by 0.1029 and it failed the predeclared +0.05 limit. It was rejected; the Kidney model was not retrained or promoted.

### Kidney missing-input experiment

The original 12-of-24 gate was not backed by the current development analysis. Using the original 24-feature model and its unchanged 0.5837266 threshold, five-fold OOF predictions were evaluated after MCAR-style masking, with rows that lacked enough source-observed values reported as excluded coverage:

| Observed inputs | Eligible source rows | Sensitivity | Specificity | Balanced accuracy | ROC-AUC | AP | Brier |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 12 (old gate) | 100.0% | 0.7814 | 0.7224 | 0.7519 | 0.8584 | 0.9037 | 0.1641 |
| 21 | 67.8% | 0.7855 | 1.0000 | 0.8927 | 0.9974 | 0.9980 | 0.0974 |
| 22 | 58.1% | 0.8000 | 1.0000 | 0.9000 | 0.9982 | 0.9984 | 0.0920 |

The minimum was set to 22 because it was the least tested level meeting the existing 0.80 sensitivity operating target; at 21, observed-fold sensitivity was 0.7855. This is a conservative internal gate, not a clinical threshold or external validity claim. It also excludes a material share of source rows, so the limitation is explicitly retained for future review rather than concealed.

## Final artifacts and interface changes

- Diabetes selected input order: `HighBP, HighChol, BMI, Smoker, Stroke, HeartDiseaseorAttack, PhysActivity, GenHlth, MentHlth, PhysHlth, DiffWalk, Sex, Age`.
- Kidney selected input order remains the original 24-feature order recorded in `configs/model_selection_manifest.json`; no Kidney feature was deleted.
- Diabetes candidate artifact: `artifacts/models/diabetes/diabetes_model_feature_reduced_feature-reduced-20261130T214551Z.cbm`; SHA-256 `b3291876c02d39b81fea92971bb61c856209f883f75a75bda5d57df205e02653`.
- Diabetes rollback checkpoint: `artifacts/models/diabetes/diabetes_model.cbm`; SHA-256 `0dcdaa3ea7fcdf6939a3a11f08c663304454016bc108e1ca20d4b779dc36e577` (unchanged).
- Kidney selected checkpoint: `artifacts/models/kidney/kidney_model.cbm`; SHA-256 `7383062a13beb2149fea92241a8e2d7c38ab19501d4c653a205abeeadace890d` (unchanged).
- Rejected Kidney candidate (not active): `artifacts/models/kidney/kidney_model_feature_reduced_feature-reduced-20261130T214608Z.cbm`; SHA-256 `97081c8dfe812f573ab2a4cfa52a735eaa6c17af7d56744a12b9131bdc4f585d`.
- `SelectedAssessmentService` now gets feature order from the checksum-verified active model manifest. The public assessment schema and backend validation reject removed/unknown Diabetes fields and report Kidney's 22-of-24 completeness policy.
- Diabetes remains a three-step assessment with 13 fields: Profile (3), Health history (8), and Lifestyle (2). Education, income, cholesterol-check history, fruit/vegetable intake, alcohol indicator, and healthcare-access fields are removed from the form and payload.
- Kidney remains a four-step form with all 24 fields optional individually. It preserves numeric NaN and categorical missing markers, and requires at least 22 supplied values before inference.
- Training, ablation, and rejected artifacts remain under ignored `artifacts/`; model binaries are not staged or committed, consistent with `.gitignore` and repository policy. The Diabetes candidate is present locally and its path/hash are in the selected model manifest. A deployment must provision this artifact through the existing model-artifact channel.

## Files changed

- `model_training/feature_ablation_study.py` and `model_training/retrain_feature_selected_models.py` — reproducible candidate evaluation, one-time holdout acceptance, and guarded promotion.
- `configs/feature_selection_manifest.json` and `configs/model_selection_manifest.json` — recorded feature decisions and active model schema/artifact metadata.
- `app/services/prediction/selected_assessment_service.py` — model-bound feature validation, removed Diabetes-field rejection, and Kidney completeness policy.
- `frontend/src/pages/AssessmentPages.jsx` — 13-field Diabetes steps and manifest-driven Kidney minimum.
- `frontend/src/pages/AssessmentPages.test.jsx`, `frontend/e2e/phase09.spec.js`, `tests/test_selected_assessment_service.py`, and `tests/test_phase08_api.py` — frontend, real API flow, schema, missing-input, and inference checks.
- `models/README.md` — selected model artifact installation and rollback instructions.
- `docs/DIABETES_KIDNEY_FEATURE_OPTIMIZATION_REPORT.md` — audit, evidence, decisions, and verification record.

## Verification

| Check | Result |
|---|---|
| Selected assessment API/service tests, phase 08 schema API, assessment report tests | 23 passed |
| Full backend/model suite (`.venv-training`) | 145 passed |
| Frontend unit tests | 46 passed |
| Production Vite build | Passed |
| Python source compilation (`model_training`, `app`, `tests`) | Passed |
| Playwright Chromium E2E against isolated Flask + Vite and real local artifacts | 3 passed (56.2s); includes Diabetes/Kidney inference and PDF download, MRI upload/viewer, history, and Assistant regression |
| Schema/artifact integrity | Diabetes feature order and SHA verified; Kidney 24-field order and baseline SHA verified |
| Responsive browser evidence | 1440x900 and 390px screenshots generated by Playwright |

Fresh local screenshots are in the ignored Playwright output folder `frontend/test-results/phase09-authenticated-pati-497d7-sessment-and-workspace-APIs/`: `diabetes-result.png`, `diabetes-result-390.png`, `kidney-stepper-polish.png`, `kidney-result.png`, and `kidney-result-390.png`. The 1440px result and stepper captures were visually reviewed.

## Remaining limitations

1. The Diabetes dataset target is a cross-sectional survey label, not a clinical diagnosis; all model scores remain uncalibrated.
2. Kidney data contain only 400 records and the held-out set only 80. Fold AUC 1.0 is not proof of external reliability; the 22-input mask rule is an internal simulation, and its coverage is only 58.1% of development rows.
3. The Diabetes model binary is ignored by Git and was not committed. The active manifest on this working copy points to the verified local candidate; a separate approved artifact transfer is required for another checkout/runtime.
4. No external cohort or prospective clinical validation was available, and no Kidney feature reduction met the acceptance rule.

## Git delivery

Branch: `feature/diabetes-kidney-feature-optimization`.

- `829e391daa10d9423197a1428b1975d9cb06a650` — feature study, selection manifest, and promoted Diabetes model metadata.
- `994e00375e0c3a86ddbf673fb15e60eeff3de5a8` — backend, frontend, and test schema alignment.
- The report and selected-artifact installation notes are committed separately; the final branch SHA is provided with delivery.

No history rewrite or force push was used.

## Integration verification on the medical-assistant branch (2026-12-01)

The feature-selection implementation above was already an ancestor of `feature/brain-reliability-medical-assistant`; the repository history was checked before attempting any duplicate model work. The optimized Diabetes schema, retained Kidney schema, inference validation, and step-based forms are therefore already present on the active release branch.

- Active selected Diabetes artifact: 13 features; local SHA-256 `b3291876c02d39b81fea92971bb61c856209f883f75a75bda5d57df205e02653` matches `configs/model_selection_manifest.json`. The original 21-feature checkpoint remains available locally as the rollback baseline.
- Active Kidney artifact: all 24 features, with 22 observed values required; local SHA-256 `7383062a13beb2149fea92241a8e2d7c38ab19501d4c653a205abeeadace890d` matches the manifest. No Kidney feature was removed.
- Passed on the active branch: **21** model-selection, serialization, selected-assessment service, and API tests; **14** Diabetes/Kidney assessment page tests. The latest full backend suite had **173 passed**, full frontend suite **61 passed**, and production build passed during the adjacent result refinement. The authenticated real-API browser run exercised both Diabetes and Kidney inference without changing their schemas.
- No additional training was started: the existing leakage-aware ablation report and candidate artifacts contain the baseline comparisons, and the selected model files/hash checks confirm the intended checkpoints. Repeating training would add no new evidence to this integration check.
- Active working branch at verification: `feature/brain-reliability-medical-assistant`; source verification was performed at HEAD `44e115edd35eaef1df0f055d330563c141776962`. The verification note is committed after that checkpoint.
- Artifact binaries remain ignored by Git and are present only in this local workspace; deployments must provision the selected Diabetes artifact through the documented model-artifact channel. No dataset, checkpoint, or patient record was added to Git.
