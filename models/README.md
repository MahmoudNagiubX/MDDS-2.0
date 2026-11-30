# Model artifacts

## Selected MDDS 2.0 inference artifacts

The selected MDDS 2.0 APIs load the five artifacts below. Their checksums, architecture metadata, thresholds, feature schemas, and training run identifiers are recorded in `configs/model_selection_manifest.json`. The runtime verifies file size and SHA-256 before loading. The Diabetes entry is the feature-reduced 13-input checkpoint accepted by the feature optimization study; the Kidney checkpoint and schema remain unchanged.

| Manifest model ID | Expected relative path | Format | Size (bytes) |
|---|---|---|---:|
| `cardiovascular_catboost` | `artifacts/models/cardiovascular/heart_model.cbm` | CatBoost | 1,243,496 |
| `diabetes_catboost` | `artifacts/models/diabetes/diabetes_model_feature_reduced_feature-reduced-20261130T214551Z.cbm` | CatBoost | 485,248 |
| `kidney_catboost` | `artifacts/models/kidney/kidney_model.cbm` | CatBoost | 14,540 |
| `brain_efficientnet_b2` | `artifacts/models/brain_classification/best_model.pt` | PyTorch state dictionary | 31,283,283 |
| `brain_unet_resnet34` | `artifacts/models/brain_segmentation/best_model.pt` | PyTorch state dictionary | 97,921,467 |

These artifacts are local ignored files. Obtain them only through a project-owner-approved copy. Place them at the exact relative paths above. If stored beneath another root, set `MDDS_SELECTED_MODEL_DIR` to the directory that contains the `artifacts/` folder. The application never downloads model files automatically. A missing artifact makes only the affected model unavailable.

The prior 21-feature Diabetes checkpoint remains a local rollback artifact at `artifacts/models/diabetes/diabetes_model.cbm` (SHA-256 `0dcdaa3ea7fcdf6939a3a11f08c663304454016bc108e1ca20d4b779dc36e577`). It is not the active model. Restoring it also requires restoring its 21-feature input schema and associated threshold in the manifest.

The source datasets and evaluations have limitations: the cardiovascular redistribution license is undeclared, kidney evaluation used a small sample, brain test splits do not establish patient-level independence, and segmentation has no confirmed negative-mask validation. These are educational screening outputs, not clinically validated diagnostic tools.

## Legacy model artifacts

No model binaries are committed to this repository. The migration keeps the inference code but excludes the artifacts until data provenance, redistribution rights, size, and privacy review are complete. The training scripts in `model_training/` create the same expected filenames when supplied with approved data.

| Artifact | Format | Size | Used by inference? | Current decision |
|---|---|---:|---|---|
| `brain_tumor_cnn_multiclass.h5` | Keras HDF5 model | 55,072,392 bytes | Legacy HTML route only | Excluded from Git (>50 MB); selected Phase 08 brain API uses the frozen PyTorch model above |
| `brain_tumor_cnn_multiclass_best.h5` | Keras HDF5 checkpoint | 55,072,392 bytes | No; training checkpoint only | Excluded from Git; not needed for inference |
| `heart_model.pkl` | Joblib/pickle model bundle | 2,539,201 bytes | Yes; required for heart inference | Excluded from Git until redistribution and privacy review; below 50 MB but rights are unverified |

The training code saves model weights/estimators and feature metadata; it does not intentionally serialize raw source rows or MRI images. Model memorization or membership leakage has not been formally evaluated. The source dataset license/provenance is not established in this migration, so no redistribution permission is claimed.

## Install approved artifacts

After receiving artifacts through a project-owner-approved channel, either create `app/data/saved_models/` and place files there with the exact names in the table, or set `MDDS_MODEL_DIR` in the private `.env` to an absolute or project-root-relative artifact directory. The brain inference service loads `brain_tumor_cnn_multiclass.h5`; the `*_best.h5` checkpoint is not used by inference. The heart service loads `heart_model.pkl`.

The training scripts also write to this directory. They require datasets that are intentionally excluded from this repository; dataset preparation and training are later phases and were not run here. There is no verified public download URL for these artifacts. Do not use an unapproved database, upload, or patient image as a substitute.

Without an artifact, the Flask app remains startable. The corresponding inference endpoint reports that its model is unavailable, and `/api/ready` reports degraded readiness.
