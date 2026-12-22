# Phase 03 — Dataset Acquisition, Audit, and Preparation Report

**Status: PASS WITH LIMITATIONS**
**Workspace:** MDDS-2.0
**Branch:** `feature/phase-03-dataset-preparation`
**Preparation timestamp:** 2026-11-28 UTC

Phase 03 acquired and prepared all four selected datasets for the five planned tasks. This phase prepared training inputs only. No classifier or segmentation model was trained, no metric was estimated, and no clinical performance claim is made.

## Acquisition and source verification

All source file checksums below were independently rechecked against `configs/dataset_manifest.json` after acquisition. The raw datasets and all row-level records remain local and Git-ignored.

| Dataset | Source/version | Retrieved (UTC) | Raw samples | Clean/prepared samples | SHA-256 | License/access |
|---|---|---:|---:|---:|---|---|
| Cardiovascular | [Kaggle Sulianova, v1](https://www.kaggle.com/datasets/sulianova/cardiovascular-disease-dataset) | 2026-11-28 20:00:55 | 70,000 | 68,694 | `b78ff607480810c3e27de3e11d52c4962a3a81dbb3d69365e1cf3394a67c2b23` | Source metadata does not declare a license; local research copy only pending rights review. |
| Diabetes and prediabetes screening | [UCI CDC Diabetes Health Indicators, ID 891](https://archive.ics.uci.edu/dataset/891/cdc+diabetes+health+indicators) | 2026-11-28 20:04:21 | 253,680 | 253,680 | `9f71fda9d4ae5f4878c99b9233b6a16accfa9a17c194116a6b78100540934964` | UCI points to linked-source terms; review before redistributing upstream CDC-derived data. |
| Chronic kidney disease | [UCI CKD, ID 336](https://archive.ics.uci.edu/dataset/336/chronic+kidney+disease) | 2026-11-28 20:04:23 | 400 | 400 | `0eeea8d17f5ad8792d854999d6ddf1602ec4e116616f6ccdfdaef0ba8109e694` | CC BY 4.0, attribution required. |
| BRISC 2025 | [Kaggle `briscdataset`, v6](https://www.kaggle.com/datasets/briscdataset/brisc2025) | 2026-11-28 20:03:10 | 6,000 classification images; 4,793 segmentation pairs | 5,894 classification records in prepared official-test-preserving manifests; 4,687 paired records after training-side leakage exclusion | `edc2295d0eb6be19aa4ecee74974db0efbb5e088ddcdfde5229e3e2bfb0d010b` | Kaggle metadata declares CC BY 4.0; verify third-party credit/scope before redistribution. |

The UCI diabetes source documents 253,680 rows, 21 predictors, and target `0 = no diabetes`, `1 = prediabetes or diabetes`; it is therefore described as screening and not as confirmed type 2 diabetes diagnosis ([UCI dataset documentation](https://archive.ics.uci.edu/dataset/891/cdc+diabetes+health+indicators)). UCI describes CKD as 400 records with 24 features and missing values, and declares CC BY 4.0 ([UCI dataset documentation](https://archive.ics.uci.edu/dataset/336/chronic+kidney+disease)).

## Prepared tabular tasks

### Cardiovascular disease

- Source `cardio_train.csv` was read as semicolon-delimited; source target `cardio` and categorical encodings were retained.
- Removed 1,306 rows by documented source-supported checks: out-of-range systolic/diastolic pressure, diastolic pressure greater than systolic pressure, and their overlaps. Rule-hit counts overlap; they must not be summed as distinct removals. No rows were removed for missing/non-numeric values, invalid categories, target, age, height, or weight.
- Source age in days was converted to years using `365.25`; BMI and pulse pressure were derived. Record ID is not a model feature.
- 41 duplicate-feature groups (82 rows) were kept together across splits; 17 groups have conflicting labels and were reported without relabeling.
- `train.csv`: 49,065; `validation.csv`: 9,814; `test.csv`: 9,815. Target distributions are recorded in the local split metadata.
- The label is cross-sectional recorded disease status; it is not a prospective 5- or 10-year risk estimate.

### Diabetes and prediabetes screening

- Used UCI ID 891 export, not an unofficial balanced copy. ID is excluded from predictors. All 253,680 rows passed target, missingness, and verified category/range checks.
- No resampling or undersampling was done. Positive prevalence is 13.9333%; negative prevalence and the majority-class accuracy baseline are 86.0667%.
- 38,000 repeated feature rows form 12,228 duplicate groups; 1,566 groups have conflicting labels. Repeats were preserved and kept within one split to avoid cross-split record leakage.
- The `Age` field remains the source's 13-level age-band category. Health-history features, including `HeartDiseaseorAttack`, remain in the schema as source-defined self-reported predictors.
- `train.csv`: 180,708; `validation.csv`: 36,545; `test.csv`: 36,427. Grouped, stratified seed-42 splits are approximately 71.4/14.3/14.3.

### Chronic kidney disease

- All 400 source rows and all 24 predictors were retained. Source names `wbcc` and `rbcc` are normalized to schema names `wc` and `rc` with source names recorded.
- 1,012 missing feature cells were retained. Numeric missing values remain NaN; categorical missing values use `__MISSING__`; recorded zeros remain zeros. No global imputation or complete-case deletion was performed.
- Target counts are 250 `ckd` and 150 `notckd`. The fixed stratified holdout has 80 records (46 `ckd`, 34 `notckd`); development has 320 (204 `ckd`, 116 `notckd`).
- Five stratified folds each validate on 64 development records. A final integrity check confirmed every development row appears in exactly one validation fold and no test row appears in CV.
- This small single-source dataset has substantial missingness and no external validation.

## BRISC 2025 image preparation

- Verified all 15,586 files listed in the source manifest against source hashes; both official manifest checksums were checked.
- Audited 6,000 classification records: official train 5,000 and official test 1,000. The official partition is retained unchanged in `classification_test_official.csv`.
- Verified all 4,793 segmentation image/mask filename pairs. No corrupt images/masks, missing/orphan pairs, or empty binary masks were found. No no-tumor masks are supplied, so none were synthesized.
- Source masks are grayscale 0–255 with antialiased values. A `>=128` threshold produces binary background/tumor labels 0/1; masks are resized with nearest-neighbor interpolation.
- Fixed class mapping is `0=glioma`, `1=meningioma`, `2=no_tumor`, `3=pituitary`. Classification input contract: RGB 260×260, bilinear resize, `[0,1]` conversion, ImageNet normalization. Segmentation image contract: RGB 256×256 with the same normalization; mask contract: binary 256×256.
- Exact pixel audit found 134 duplicate groups covering 278 samples. Perceptual-hash candidate retrieval considered 243,251 pairs; 1,346 candidates with dHash Hamming distance <=3 were reviewed with SSIM, with 45 confirmed near-duplicate pairs at SSIM >=0.98. Confirmed duplicate groups are constrained to a single prepared split.
- There are 92 duplicate groups linking official train and test; 106 affected training-side images (99 meningioma, 7 pituitary) were excluded from train/validation candidates. Official test remains 1,000. `classification_test_clean.csv` contains 984 duplicate-controlled records after collapsing 16 repeated test groups; no conflicting-label test groups were found.
- Prepared classification rows: 4,191 train, 703 validation, 1,000 official test. Prepared segmentation pairs: 3,297 train, 530 validation, 860 official test. The same MRI has consistent task split assignments; the cross-task check found 0 mismatches.
- There are no trustworthy patient identifiers. Duplicate control is a safeguard and does not establish patient-level independence. The clean test manifest is a separate evaluation option; it does not replace the preserved official test partition.
- Local QC contact sheets were created and reviewed for all four classes and image/mask overlay alignment. They remain ignored local artifacts.

## Training input and hardware smoke tests

`model_training/prepare_datasets.py` produced schemas, split metadata, row manifests, and CatBoost Pool-compatible samples. A 128-row smoke sample loaded for each tabular dataset with the expected feature order and categorical indices. No tabular model was fit.

Brain loaders yielded finite tensors with these shapes:

- Classification: `N×3×260×260`; class indices 0–3.
- Segmentation: images `N×3×256×256`; masks `N×1×256×256` with values `{0,1}`.
- An EfficientNet-B2 forward pass returned four logits; a U-Net/ResNet34 forward pass returned one-channel 256×256 logits. These were random-weight architecture checks only; no pretrained weights were downloaded and no training occurred.

Environment verified in `.venv-training`:

| Component | Version/status |
|---|---|
| Python | 3.12.10 |
| PyTorch / Torchvision | 2.11.0+cu128 / 0.26.0+cu128 |
| CUDA runtime / available | 12.8 / true |
| GPU | NVIDIA GeForce RTX 4050 Laptop GPU, 6 GB |
| CatBoost | 1.2.10 |
| NumPy / pandas / scikit-learn / Pillow | 2.5.5 / 3.1.1 / 1.7.2 / 13.0.0 |
| Segmentation Models PyTorch | 0.6.0 |
| `pip check` | passed |
| Free space on `C:` at final check | 6,015,434,752 bytes (~5.6 GiB) |

The installed training dependency pins are in `requirements-training.txt`; Flask runtime dependencies remain separate.

## Validation and tests

Commands run:

```powershell
.\.venv-training\Scripts\python.exe model_training\prepare_datasets.py acquire
.\.venv-training\Scripts\python.exe model_training\prepare_datasets.py prepare
.\.venv-training\Scripts\python.exe model_training\prepare_datasets.py refresh-registry
.\.venv-training\Scripts\python.exe -m pytest tests\test_dataset_preparation.py tests\test_brain_data_loaders.py -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv-training\Scripts\python.exe -m pip check
.\.venv-training\Scripts\python.exe -m compileall -q model_training tests
```

Results:

- Dataset preparation/loader tests: **11 passed**.
- Existing application regression suite: **31 passed, 1 skipped**.
- Training environment dependency check and Python compile check: passed.
- Independent prepared-output integrity check: **15/15 checks passed**, including source checksums, tabular duplicate-group split disjointness, kidney fold/test separation, BRISC duplicate-group disjointness, preserved official test count, and cross-task split alignment.
- CUDA tensor operation and both planned architecture shape checks passed.

Automated tests use small synthetic fixtures and do not download datasets or perform model fitting. The full-data audit and loader smoke outputs are recorded under local `data/manifests/`; row-level manifests are not tracked. GPU architecture checks are smoke tests, not accuracy evaluation.

## Reproduction

From the project root on Windows with Python 3.12:

```powershell
py -3.12 -m venv .venv-training
.\.venv-training\Scripts\python.exe -m pip install -r requirements-training.txt
.\.venv-training\Scripts\python.exe model_training\prepare_datasets.py acquire
.\.venv-training\Scripts\python.exe model_training\prepare_datasets.py prepare
.\.venv-training\Scripts\python.exe -m pytest tests\test_dataset_preparation.py tests\test_brain_data_loaders.py -q
```

The BRISC review is CPU-intensive. The script skips a complete download when source metadata and archive checksum match; raw archives and prepared records are local-only.

## Limitations and Phase 04 readiness

- The cardiovascular Kaggle source does not declare a redistribution license. Data remains local; obtain a rights decision before redistribution.
- The diabetes target is a survey-based combined prediabetes/diabetes label. CKD has only 400 records and substantial missingness.
- BRISC lacks trustworthy patient IDs. Duplicate control reduces detected leakage but cannot establish patient-level independence or clinical generalization.
- No clinical model evaluation, external validation, calibration, or prospective risk estimation was performed.

The prepared local inputs are ready to begin Phase 04 CatBoost work and later brain training phases, subject to the dataset-specific limitations above. Phase 04 training has **not** started.
