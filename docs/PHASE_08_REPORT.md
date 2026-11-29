# Phase 08 Report — Backend Integration

## Status

**PASS WITH LIMITATIONS.** The frozen models, patient workspace, same-origin JSON API, private MRI assets, stored-result reports, and consented assistant context are implemented. Real inference and a synthetic end-to-end API workflow have been executed. Groq live verification is blocked because no `GROQ_API_KEY` is configured. Model artifacts and raw data remain local and are not committed.

## Runtime and Model Loading

The verified application/inference environment is `.venv-training` (Python 3.12.10). Flask remains available in `.venv` for the legacy backend regression suite; selected model inference runs in the unified environment installed from `requirements-training.txt` and `requirements-app-inference.txt`.

Selected model files load lazily on first inference. Each load checks artifact size and SHA-256 against `configs/model_selection_manifest.json`, then checks CatBoost feature order or PyTorch checkpoint architecture and class mapping. Loaded objects are cached per process. Tabular models run on CPU. PyTorch selects CUDA when available and falls back to CPU. Health/readiness checks do not load models or call external providers.

Verified runtime packages: Flask 3.1.3, Flask-WTF 1.3.0, Groq SDK 1.7.0, Pydantic 2.14.4, Requests 2.34.2, CatBoost 1.2.10, PyTorch 2.11.0+cu128, Torchvision 0.26.0+cu128, and segmentation-models-pytorch 0.6.0. `pip check` passed in the training environment. CUDA 12.8 was available on the NVIDIA GeForce RTX 4050 Laptop GPU (6,438,780,928 bytes reported VRAM); a CUDA tensor operation passed.

## Frozen Model Integration and Integrity

All five local artifacts loaded and produced real inference. Hashes below matched the manifest before and after the integration smoke run. The source files remain untracked/ignored.

| Module | Architecture / local artifact | Version | Frozen threshold | Bytes | SHA-256 |
|---|---|---|---:|---:|---|
| Cardiovascular | CatBoostClassifier · `artifacts/models/cardiovascular/heart_model.cbm` | `phase04-cardiovascular-20261128T214859Z` | 0.37372343874295527 | 1,243,496 | `7c0c0281c4dc84a5614778b4cc36d0d681ed3e96ddb474336968f8e283d8e336` |
| Diabetes & prediabetes | CatBoostClassifier · `artifacts/models/diabetes/diabetes_model.cbm` | `phase04-diabetes-20261128T215300Z` | 0.49085744660095865 | 560,952 | `0dcdaa3ea7fcdf6939a3a11f08c663304454016bc108e1ca20d4b779dc36e577` |
| Kidney disease | CatBoostClassifier · `artifacts/models/kidney/kidney_model.cbm` | `phase04-kidney-20261128T215405Z` | 0.5837266230818311 | 14,540 | `7383062a13beb2149fea92241a8e2d7c38ab19501d4c653a205abeeadace890d` |
| Brain classification | EfficientNet-B2 · `artifacts/models/brain_classification/best_model.pt` | `phase05-brain-classification-20261128T232827Z` | Argmax; softmax scores are uncalibrated | 31,283,283 | `5cd851bac9cbc14d81b45827ca4c6f8b856e24a253d5847040461a6fd38f6bc7` |
| Brain segmentation | U-Net/ResNet34 · `artifacts/models/brain_segmentation/best_model.pt` | `phase06-brain-segmentation-20261129T005218Z` | 0.3 | 97,921,467 | `f61f86be67a6779b909626f222dfa4e25ce69efd1444de1e521a89ad24567262` |

Cardiovascular, diabetes, and kidney inference use the manifest feature order and CatBoost-native SHAP values in positive-class raw-margin space. The model score is explicitly marked uncalibrated. Kidney assessment requires at least 12 observed features out of 24; numeric nulls remain missing and categorical nulls use the trained token. Brain inputs use the trained RGB/ImageNet preprocessing; class order is verified against the manifest and checkpoint. Grad-CAM is an influence visualization, not a tumor boundary. U-Net uses the manifest threshold, produces a binary mask aligned to uploaded image dimensions, and is run only when the classifier predicts a tumor class. Negative-mask behavior was not evaluated in Phase 06, so no-tumor segmentation is not presented as evidence of absence.

The legacy cardiovascular form now submits the selected CatBoost fields and writes to the unified assessment history and report service. The legacy brain HTML page still calls its historical inference wrapper; the new React-facing `/api/assessments/brain` endpoint uses EfficientNet-B2 and U-Net. The local model and upload files required by that endpoint are not included in a fresh Git clone.

## Patient Workspace, Ownership, and Privacy

Added a user-owned optional profile for demographics, measurements, conditions, allergies, medications, family history, smoking/activity, and saved assistant-context consent. Consent is off by default. A per-turn opt-in is also required before profile or assessment context is exposed to the agent tools. User identity is derived from the active Flask session; API clients cannot select a patient ID.

The unified `assessments` and `assessment_assets` tables store versioned results, validated inputs, explanations, limitations, completion status, and private MRI asset references. History, dashboard summaries, deletion, report access, and asset reads are scoped to the owning user. Deleting an assessment also removes its private asset directory. MRI assets are stored under the private instance path, stripped of source metadata for display, and served with ownership checks and no-store headers. MRI files are never transmitted to Groq.

The current `instance/app.db` originally contained `users`, `prediction_logs`, and `chat_logs`. Before its schema update, a verified copy was created outside the repository at:

`C:\Users\mahmo\Documents\MDDS_Backups\Phase08_appdb_20261129_161745_225989.sqlite3`

The 28,672-byte backup passed SQLite integrity validation and SHA-256 `a3358759e8114efe871b3f052d2e7901e687ca096406c6b861f6004ece8817b8`. The additive migration was then applied to `instance/app.db`. Existing row counts for every prior table were preserved; the new profile/assessment tables and metadata column exist; `integrity_check` passed; `foreign_key_check` returned zero errors; the backup remains unchanged. A separate temporary-copy test verifies rollback on an incompatible schema. No original legacy repository database or patient records were imported.

## REST API

The React handoff is [API_CONTRACTS.md](API_CONTRACTS.md). Implemented groups include:

- Session auth and CSRF: `/api/auth/*`.
- Profile/dashboard: `/api/patient/*`.
- Schema discovery: `GET /api/assessment-schemas`.
- All four model workflows: `POST /api/assessments/{heart,diabetes,kidney,brain}`.
- Owned history/detail/deletion/assets/reports: `/api/assessments/*`.
- Medical assistant: `POST /api/assistant/chat` with its compatible CSRF route.
- System: `/api/health` and `/api/ready`.

State-changing requests require the Flask-WTF CSRF token in `X-CSRFToken`. Errors use safe JSON error objects, except assistant service-unavailable responses, which retain the assistant's structured response contract. The readiness endpoint reports unloaded models as `not_loaded`, missing artifacts as `missing`, and an API-key-present assistant as `configured_unverified`; it performs no heavyweight inference or external call.

## Medical Assistant and External Sources

The Phase 07 agent was reused. Its tools read only the authenticated user's saved profile and stored assessments after consent. Retrieved model metadata, scores, SHAP summaries, segmentation summaries, and limitations remain screening evidence, not diagnoses. The agent cannot modify a profile or execute a new assessment.

Live MedlinePlus search for the generic topic “high blood pressure” returned three source-backed topics from `medlineplus.gov`. Live DailyMed retrieval by one exact product SPL SET ID returned HTTP 200 XML and parsed 28 label sections from the official endpoint described by the [DailyMed REST service documentation](https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm) and its [SET ID resource](https://dailymed.nlm.nih.gov/dailymed/webservices-help/v2/spls_setid_api.cfm). Generic searches with many possible labels remain explicitly ambiguous; the tool will not pick an arbitrary formulation.

`GROQ_API_KEY` is not configured in this environment. No credential was generated or displayed. Automated provider behavior is mocked; live Groq model access and a live final structured response remain unverified. Local application startup and non-LLM workflows do not require the key.

## Real Integration Workflow and Latency

`python -m scripts.phase08_real_smoke` ran from `.venv-training` using a temporary SQLite database and temporary private instance directory. It loaded/checksummed all five real artifacts, registered two synthetic accounts, saved a synthetic profile, ran heart/diabetes/kidney API inference and the legacy heart-page CatBoost path, ran brain classification/Grad-CAM/U-Net on one local authorized BRISC clean-test image, retrieved owner-only MRI/mask assets, generated five valid PDFs, read consented context, verified the second account received 404 for the first account's assessment and MRI asset, and verified logout. Temporary test data and images were removed at exit.

The final smoke run used one unrecorded warm-up per model and five synchronized service-inference measurements. Median/mean latency was 81.7/83.0 ms for cardiovascular, 74.6/71.3 ms for diabetes, 27.2/25.9 ms for kidney, and 805.0/806.2 ms for the brain classification + Grad-CAM + segmentation service. The tabular service measurements include SHAP generation; the brain service measurement includes image decoding, model preprocessing, classification, Grad-CAM, segmentation, and generated image bytes, but not database persistence or Flask JSON serialization.

Cold model-load time in that fresh process was 521.4 ms cardiovascular, 11.1 ms diabetes, 7.9 ms kidney, 14,393.8 ms EfficientNet-B2, and 2,825.8 ms U-Net. These are single-process cold-load observations and include first-use Python/CUDA initialization effects; they are not a startup benchmark. The models remained cached afterward.

One measured end-to-end Flask test-client request per API route after warm-up took 89.4 ms cardiovascular, 78.6 ms diabetes, 43.0 ms kidney, and 1,108.0 ms brain. For the tabular requests, the measured API components were input validation/preprocessing (0.03/0.12/0.07 ms), CatBoost Pool construction (3.59/7.15/6.68 ms), model inference (0.54/0.38/0.81 ms), SHAP (67.10/49.38/12.42 ms), database persistence (15.29/17.33/19.83 ms), and JSON serialization (0.16/0.11/0.30 ms), respectively. Brain components were image decode 4.10 ms, classifier preprocessing 6.43 ms, classifier forward 90.87 ms, Grad-CAM 102.81 ms, segmentation preprocessing 6.65 ms, segmentation forward 17.99 ms, asset encoding 611.36 ms, database persistence 16.40 ms, and JSON serialization 0.11 ms; remaining route work was 251.31 ms. The complete single-run times are illustrative measurements, not benchmark guarantees.

CUDA was used for both brain models. Peak PyTorch allocated memory after warm-up and inference was 342,892,544 bytes. `GET /api/health` returned 200 on a fresh isolated app; `/api/ready` correctly returned degraded/503 because models were still `not_loaded` and Groq was unavailable, without forcing model loads or external calls.

These runs verify technical execution only. They do not measure model accuracy or establish clinical utility, calibration, patient-level independence, or generalization. Phase 04–06 evaluation results remain in their respective reports and are not repeated as Phase 08 claims.

## Test Results

Final regression results:

| Environment | Command | Result |
|---|---|---|
| Backend `.venv` | `\.venv\Scripts\python.exe -m pytest -q -rs` | 111 passed, 4 skipped. |
| Unified `.venv-training` | `\.venv-training\Scripts\python.exe -m pytest -q -rs` | 119 passed, 0 skipped. |
| Backend dependency consistency | `\.venv\Scripts\python.exe -m pip check` | Passed; no broken requirements. |
| Unified dependency consistency | `\.venv-training\Scripts\python.exe -m pip check` | Passed; no broken requirements. |
| Python compilation | `\.venv-training\Scripts\python.exe -m compileall -q app scripts tests model_training` | Passed. |
| Real model / workspace smoke | `\.venv-training\Scripts\python.exe -m scripts.phase08_real_smoke` | Passed with all five real artifacts; synthetic workflow, ownership, reports, SHAP, Grad-CAM, and segmentation verified. |
| Tracked-file secret/path scan | Gitleaks unavailable; targeted scan of tracked text files and forbidden Git paths | No findings; `.env.example` is the only tracked environment template. |

Mocked external-provider tests are separate from the live MedlinePlus and DailyMed checks above. Real model integration was executed by the isolated smoke script; ordinary tests also use fake/synthetic inputs.

The four backend-suite skips are training/model utility tests that require PyTorch or CatBoost, which are not installed in `.venv`; the same repository tests ran in `.venv-training` and passed. Gitleaks was not installed, so a targeted scan checked tracked text files for common credential formats and checked tracked paths for databases, datasets, uploads, bytecode, and model binaries without printing values.

## Git Checkpoint

Work is on `feature/phase-08-backend-integration`. Focused local commits created for Phase 08 are:

- `aa0846c` `feat(models): add frozen model runtime and tabular inference`
- `d559ab5` `feat(patient): add additive profile and assessment storage`
- `dae4d5c` `feat(models): add protected brain analysis pipeline`
- `39cb704` `feat(api): add patient workspace and assessment endpoints`
- `7c92955` `fix(api): standardize assistant error responses`
- `64677ab` `fix(db): make workspace schema migration atomic`
- `6cb37f2` `feat(models): route legacy heart screening through CatBoost`
- `443b4ce` `fix(api): normalize oversized request errors`
- `67bc81f` `chore(runtime): document unified model inference environment`
- `382e986` `fix(models): enforce frozen brain metadata and policy`
- `8c7640a` `feat(api): expose validated model input schemas`
- `747a296` `test(api): isolate private app instance data`
- `9a0a8d0` `test(integration): verify real model workspace workflow`
- `2883b33` `test(perf): capture warmed model inference latency`

No commit was pushed or merged. No model binary, dataset, SQLite database, MRI image, credential, or virtual environment is tracked.

## Known Limitations and Phase 09 Handoff

- Groq live behavior remains blocked by the absent API key.
- Selected artifact binaries and BRISC data are local and ignored; a clean clone must install the approved model artifacts and authorized local data before inference readiness becomes available.
- The legacy brain HTML form remains on its historical inference wrapper. Phase 09 should use the verified selected-model REST API.
- The first EfficientNet load took about 14.4 seconds in the measured fresh process; first-use model loading includes disk and CUDA initialization. Warmed inference was substantially shorter. The single-process timings are not production benchmarks.
- Cardiovascular scores classify a cross-sectional recorded label; diabetes target combines prediabetes and diabetes; kidney evaluation is based on 400 records; brain data has no trustworthy patient IDs; segmentation test data contains no confirmed negative masks. None of these models is clinically validated.
- The migrated SQLite file contains existing legacy rows preserved locally. Its backup is outside the repository and no database file is staged.

Phase 09 can begin against [API_CONTRACTS.md](API_CONTRACTS.md). Use the startup commands in the repository [README.md](../README.md), the same-origin session and CSRF flow, and show model output only as an educational screening result with the returned limitations.
