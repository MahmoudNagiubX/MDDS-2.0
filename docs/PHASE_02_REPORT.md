# Phase 02: Backend recovery report

## Initial findings and reproduced failures

- The local working tree was already heavily modified and had unresolved
  conflicts, including `app/__init__.py`, page templates, static assets, and
  `instance/app.db`. Those changes were preserved; no branch switch, commit, or
  push was performed.
- The active Python interpreter could not import Flask, reproducing startup
  failure with `ModuleNotFoundError: No module named 'flask'`. A project-local
  Python 3.12 environment now provides the declared runtime dependencies.
- Several HTML templates in the working tree were empty. Their page contents
  matched both Git conflict stages, so the existing contents were restored.
- Model artifact inspection showed the serialized heart model expects the
  feature order stored with the artifact and scikit-learn 1.7.2. The brain
  training code sorts classes as glioma, meningioma, no_tumor, pituitary; the
  saved Keras model accepts 128 by 128 RGB pixel values and contains rescaling.
- The configured old Groq model ID has been retired. The default now uses a
  currently supported model, while `GROQ_MODEL_ID` remains configurable.

## Recovery and refactoring

- Recovered Flask initialization, project-root configuration, SQLite connection
  handling, session/CSRF behavior, and Windows-safe model paths.
- Added liveness/readiness routes that do not load models or contact providers.
- Validated heart features and categories against saved training metadata;
  retained age in years, ordered features by the artifact, and describe scores
  as uncalibrated educational outputs.
- Made brain inference lazy, checked image format/content, preserved the
  model's input scale, and moved uploads to private per-session storage.
- Kept chat optional, limited provider calls to the current user message, and
  removed diagnosis/prescription claims from its system prompt.
- Preserved SQLite rows and schema. No migration or live database write was
  performed during recovery; tests use isolated temporary databases.
- Added minimal setup documentation, API inventory, and focused tests.

## Environment and verification

- Python 3.12.10; Flask 3.1.3; Flask-WTF 1.3.0; scikit-learn 1.7.2;
  TensorFlow 2.21.0; NumPy 2.5.5; Pandas 3.1.1; Joblib 1.6.0; ReportLab 5.1.2;
  Groq 1.7.0; Pillow 13.0.0; Pytest 9.2.0.
- Automated suite: 21 tests passed. Tests use temporary SQLite databases and
  mocks for provider calls and heavyweight inference where applicable.
- Real smoke tests loaded the heart artifact and the brain H5 artifact. Heart
  inference used the saved feature order; brain input/output shapes and class
  order matched the training code. Synthetic inputs produced finite outputs.
  These checks demonstrate execution only, not model accuracy or clinical
  validity.
- TensorFlow 2.21.0 is CPU-only on this Windows installation; GPU inference was
  not tested. The chatbot provider was not contacted, so live credentials and
  service reachability remain unverified.

## Remaining limitations and status

- The repository still has pre-existing unresolved merge conflicts and user
  modifications, including the database conflict. Resolve those separately
  before committing or merging this work.
- No live provider call was made. Chat availability depends on a valid key and
  supported Groq model configuration.
- Model smoke tests are not clinical validation, calibration, or evaluation.

**Phase status: PASS WITH LIMITATIONS.** The backend was recovered and its
automated suite and real-model execution smoke checks passed. Remaining Git
conflicts, provider reachability, GPU execution, and clinical validity are
explicitly outside what was verified here.
