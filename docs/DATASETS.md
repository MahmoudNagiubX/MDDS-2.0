# Dataset Sources and Preparation

All downloaded source files, cleaned records, row-level split manifests, and MRI quality-control images are local-only. The repository ignores `data/raw/`, `data/processed/`, `data/qc/`, and row-level CSV manifests. Only preparation code, aggregate metadata, schemas, and documentation belong in Git.

## Acquisition

Use Python 3.12 in the dedicated training environment:

```powershell
.\.venv-training\Scripts\python.exe model_training\prepare_datasets.py acquire
.\.venv-training\Scripts\python.exe model_training\prepare_datasets.py prepare
```

`acquire` records a source version, retrieval time, and SHA-256. It keeps the raw archive or UCI CSV immutable and refuses to overwrite an incomplete prior file. Kaggle downloads use the public dataset endpoint; restricted access is not bypassed. UCI data comes from its published `data.csv` endpoint.

| Task | Selected source | Target | Access and license notes |
|---|---|---|---|
| Cardiovascular | [Kaggle: Cardiovascular Disease dataset](https://www.kaggle.com/datasets/sulianova/cardiovascular-disease-dataset) | `cardio`: recorded absence/presence | Kaggle metadata does not declare a license. Keep the raw source local; do not redistribute without a separate rights review. |
| Diabetes and prediabetes screening | [UCI CDC Diabetes Health Indicators, ID 891](https://archive.ics.uci.edu/dataset/891/cdc+diabetes+health+indicators) | `0`: no diabetes; `1`: prediabetes or diabetes | UCI points to the source license; its linked source declares CC0 1.0. Recheck upstream terms before redistributing the CDC-derived data. |
| Chronic kidney disease | [UCI Chronic Kidney Disease, ID 336](https://archive.ics.uci.edu/dataset/336/chronic+kidney+disease) | `ckd` / `notckd` | UCI declares CC BY 4.0. |
| Brain classification and segmentation | [BRISC 2025, Kaggle owner `briscdataset`](https://www.kaggle.com/datasets/briscdataset/brisc2025), version recorded in the local registry | Glioma, meningioma, no tumor, pituitary; binary tumor masks where provided | Kaggle metadata declares CC BY 4.0. Keep the original images local; confirm third-party credits and license scope before redistribution. See the [BRISC data descriptor](https://doi.org/10.1038/s41597-026-06753-y). |

The acquisition metadata is stored in `configs/dataset_manifest.json`. It contains aggregate source information and no source rows or credentials. Do not commit raw datasets, prepared patient-level rows, or image files.

## Data Dictionaries and Cleaning

### Cardiovascular

The source CSV is semicolon-delimited and has 70,000 records. `id` is retained only in the local row manifest. Source age is in days and becomes `age_years = age / 365.25`. Height is interpreted in centimetres, weight in kilograms, and blood pressure in mmHg. BMI and pulse pressure are derived as `weight / (height_m ** 2)` and `ap_hi - ap_lo`.

Rows with missing/non-numeric required values, age outside 1–120 years, non-positive height/weight, systolic pressure outside 30–300 mmHg, diastolic pressure outside 20–300 mmHg, diastolic pressure greater than systolic pressure, unsupported source encodings, or an invalid target are rejected and counted. These are conservative input plausibility checks; statistical extremes inside those limits are retained. Duplicate feature groups are kept together when splitting. Conflicting labels for identical feature vectors are reported and are not silently rewritten.

`cardio=0/1` is a cross-sectional dataset label. It is not an individual prospective 5- or 10-year cardiovascular risk estimate.

### Diabetes and Prediabetes Screening

Use the official UCI export, not a balanced Kaggle variant. The source contains 253,680 rows, 21 predictors, an ID, and the binary target. `ID` is not a feature. The target `1` combines prediabetes and diabetes. The product wording is **Diabetes and Prediabetes Screening**, not a confirmed type 2 diabetes diagnosis.

Feature categories are preserved as documented by UCI. `Age` is a 13-level age-band code, not a literal age. Health-history features such as `HeartDiseaseorAttack` remain legitimate source predictors, but their self-reported cross-sectional nature must be respected in the eventual user flow. Missing/non-numeric required values and source category/range violations are rejected and counted. No balancing, resampling, or target relabeling occurs before splitting.

The source target is imbalanced, so the majority-class accuracy baseline and both class prevalences are recorded in split metadata. Accuracy alone is not an adequate model evaluation measure.

### Chronic Kidney Disease

The UCI export contains 400 records, 24 predictor fields, and a binary target. The downloaded CSV names white and red blood-cell counts `wbcc` and `rbcc`; the prepared schema uses `wc` and `rc` while retaining those source names in metadata. The UCI dictionary does not specify units for every variable; unknown units remain unknown and are not inferred.

Whitespace and common missing tokens are normalized. Numeric missing values remain `NaN`; categorical missing values become `__MISSING__` for CatBoost. Numeric zeros remain recorded zeros. No global imputation or complete-case deletion is applied. The test set is a fixed stratified 20% holdout. Five stratified, group-aware cross-validation folds cover only the remaining development data.

### BRISC 2025

The official BRISC 2025 release supplies classification train/test folders and paired segmentation images/masks for tumor-positive images. The code verifies the official manifest checksums, every listed file checksum, labels, dimensions, split membership, and filename-based image/mask pairing. It does not synthesize empty masks for no-tumor classification images; no-tumor records have no source segmentation pair.

Class indices are fixed as:

```json
{
  "0": "glioma",
  "1": "meningioma",
  "2": "no_tumor",
  "3": "pituitary"
}
```

Classification preprocessing is RGB, 260 × 260, bilinear resize, float32 scaling to `[0,1]`, then ImageNet normalization. Segmentation images use RGB, 256 × 256, bilinear resize and the same normalization. Source masks are grayscale with antialiased edge intensities; they are thresholded at 128 to labels 0/1, then resized with nearest-neighbor interpolation. The original images and masks are left unchanged.

Exact duplicate detection uses file SHA-256 and decoded RGB pixel hashes. Near-duplicate candidates use a 64-bit difference hash with band-indexed candidate retrieval, followed by structural-similarity review; candidate similarity alone does not merge samples. Confirmed duplicate groups remain within one split. Any train-side group overlapping the official test split is removed from the training/validation candidates, while the official test manifest is preserved. A separate deduplicated `classification_test_clean.csv` is provided when there are repeated or label-conflicting test groups.

BRISC source metadata has no trustworthy patient identifier. Pixel and perceptual grouping is a leakage safeguard, not proof of patient-level independence or clinical generalization. The official test partition is kept for traceability; the clean manifest is the duplicate-controlled evaluation candidate.

## Split Policy

Cardiovascular and diabetes data use deterministic `StratifiedGroupKFold` with seed 42, assigning one of seven folds to validation, one to test, and five to training. This produces approximately 71.4/14.3/14.3 splits while keeping identical feature groups together. Actual row counts and class distributions are saved rather than claimed to be exact percentages.

Kidney disease uses a fixed 20% held-out test set, then five CV validation folds within the 80% development subset. BRISC preserves its official test split and creates a grouped, stratified validation fold from the official training data after excluding any training-side duplicates of the official test images.

The row-level manifests contain source IDs, split names, and duplicate-group IDs. They remain local and are ignored by Git. Prepared CSVs contain model feature columns and target only; identifiers are excluded from model inputs.

## Citations and Limitations

- [UCI CDC Diabetes Health Indicators](https://archive.ics.uci.edu/dataset/891/cdc+diabetes+health+indicators)
- [UCI Chronic Kidney Disease](https://archive.ics.uci.edu/dataset/336/chronic+kidney+disease)
- [BRISC data descriptor](https://doi.org/10.1038/s41597-026-06753-y)
- [Cardiovascular Disease dataset source](https://www.kaggle.com/datasets/sulianova/cardiovascular-disease-dataset)

These public research datasets are not evidence of clinical validity. No model is trained by the Phase 03 preparation command. Small samples, cross-sectional targets, missing patient identifiers, and dataset-specific label definitions limit generalization.
