# Legacy model artifacts

No model binaries are committed to this repository. The migration keeps the inference code but excludes the artifacts until data provenance, redistribution rights, size, and privacy review are complete. The training scripts in `model_training/` create the same expected filenames when supplied with approved data.

| Artifact | Format | Size | Used by inference? | Current decision |
|---|---|---:|---|---|
| `brain_tumor_cnn_multiclass.h5` | Keras HDF5 model | 55,072,392 bytes | Yes; required for brain MRI inference | Excluded from Git (>50 MB); use an approved external copy or train locally after dataset authorization |
| `brain_tumor_cnn_multiclass_best.h5` | Keras HDF5 checkpoint | 55,072,392 bytes | No; training checkpoint only | Excluded from Git; not needed for inference |
| `heart_model.pkl` | Joblib/pickle model bundle | 2,539,201 bytes | Yes; required for heart inference | Excluded from Git until redistribution and privacy review; below 50 MB but rights are unverified |

The training code saves model weights/estimators and feature metadata; it does not intentionally serialize raw source rows or MRI images. Model memorization or membership leakage has not been formally evaluated. The source dataset license/provenance is not established in this migration, so no redistribution permission is claimed.

## Install approved artifacts

After receiving artifacts through a project-owner-approved channel, either create `app/data/saved_models/` and place files there with the exact names in the table, or set `MDDS_MODEL_DIR` in the private `.env` to an absolute or project-root-relative artifact directory. The brain inference service loads `brain_tumor_cnn_multiclass.h5`; the `*_best.h5` checkpoint is not used by inference. The heart service loads `heart_model.pkl`.

The training scripts also write to this directory. They require datasets that are intentionally excluded from this repository; dataset preparation and training are later phases and were not run here. There is no verified public download URL for these artifacts. Do not use an unapproved database, upload, or patient image as a substitute.

Without an artifact, the Flask app remains startable. The corresponding inference endpoint reports that its model is unavailable, and `/api/ready` reports degraded readiness.
