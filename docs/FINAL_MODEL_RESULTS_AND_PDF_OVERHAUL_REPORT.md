# MDDS 2.0 — Model Results, PDFs, and Assistant Rail

**Branch:** `feature/assistant-validation-background-pass`

**Scope:** cardiovascular, diabetes, kidney, and Brain MRI result presentation; generated PDF reports; removal of the Medical Assistant step rail.

## Findings and output integrity

- The tabular models continue using their existing frozen CatBoost artifacts, feature order, preprocessing, class thresholds, and API contracts. No models were retrained and no threshold or inference preprocessing was changed.
- Tabular positive-score mapping now checks the selected model's `classes_` order against the manifest output schema. Kidney's `notckd`/`ckd` mapping is handled explicitly for the classifier's `[0, 1]` class order. Unexpected classes, probability shapes, non-finite/out-of-range values, and non-normalized probability rows are rejected before a result is stored.
- Regression fixtures lock the existing model outputs for a fixed valid input: cardiovascular score `0.5388654117` at threshold `0.3737234387`; diabetes `0.1396432420` at `0.4908574466`; kidney `0.5953060167` at `0.5837266231`. These remain uncalibrated model scores, not clinical risk estimates.
- Cardiovascular results identify the cross-sectional dataset label and do not call it a 5- or 10-year risk. Diabetes results identify the self-reported survey target. Kidney results do not invent CKD stage or eGFR.
- Diabetes' income, education, age-band, and sex fields remain in the model input schema and inference. They are omitted from the primary result summary and hidden from the SHAP list; the model was not changed to make the screen shorter.
- MRI class scores are shown only when class names, ranges, normalized sum, predicted-class maximum, and `model_score` agree. The four displayed classes remain the model's raw, uncalibrated softmax outputs.
- Segmentation masks with zero highlighted pixels now return `empty_mask` and omit mask/overlay assets. The UI and PDF say no region was highlighted; Grad-CAM remains separate. Existing mask dimensions and private asset authorization remain unchanged.

## Result screens

- Cardiovascular, diabetes, and kidney share a clearer result hierarchy: finding first, accurately labeled score and threshold, up to five SHAP contributions, and a compact module-specific key-input list.
- Irrelevant dataset demographics, full-form dumps, repeated metadata, and secondary technical details were removed from primary result content. SHAP bars remain directional model contributions, with a concise note that they are not causal.
- The MRI viewer keeps the original image, view tabs, zoom/pan/reset, opacity controls, classification scores, segmentation state, and download action. The architecture names were removed from its header. An empty segmentation is not presented as a successful region.
- The Medical Assistant's top workflow/progress rail and its derived state were removed. Suggestions, consent, conversation, response rendering, and composer remain in place.
- A narrow-screen result header was adjusted so its title can shrink beside the theme and account controls.

## PDF reports

All four reports now use MDDS branding, consistent typography and spacing, a prominent finding, a score/threshold indicator where meaningful, concise key inputs, and SHAP or class-score visualizations when supported. Brain MRI reports include the original image and the actual Grad-CAM/segmentation assets when available, preserve their aspect ratios, and distinguish an empty mask from an available region. Each verified browser-generated PDF is one A4 page with a numbered footer.

The Diabetes report no longer includes income, education, age band, or sex in its key-input summary. It retains the actual model result and concise target description. No generated PDF is a raw dump of every submitted field.

## Browser evidence

The Chromium E2E workflow exercised the real Flask endpoints and frozen model artifacts. Result layouts were checked at 1440×900, 1280×800, 1024×768, 768×900, and 390×844; the four result/viewer pages passed horizontal-overflow checks at the responsive widths. Light results, a dark result, assistant initial/conversation/dark/mobile states, and all four actual downloaded PDFs were captured.

Committed screen and PDF-page captures:

| Evidence | Screenshot |
|---|---|
| Cardiovascular result, desktop | [1440×900](screenshots/final-model-results-overhaul/heart-result-1440x900.png) |
| Cardiovascular result, mobile | [390px](screenshots/final-model-results-overhaul/heart-result-390.png) |
| Cardiovascular result, dark | [1440×900](screenshots/final-model-results-overhaul/heart-result-dark-1440x900.png) |
| Diabetes result | [Desktop](screenshots/final-model-results-overhaul/diabetes-result-1440x900.png) · [390px](screenshots/final-model-results-overhaul/diabetes-result-390.png) |
| Kidney result | [Desktop](screenshots/final-model-results-overhaul/kidney-result-1440x900.png) · [390px](screenshots/final-model-results-overhaul/kidney-result-390.png) |
| Medical Assistant | [Initial](screenshots/final-model-results-overhaul/assistant-initial-1440x900.png) · [Conversation](screenshots/final-model-results-overhaul/assistant-conversation-1440x900.png) · [Dark](screenshots/final-model-results-overhaul/assistant-dark-1440x900.png) · [390px](screenshots/final-model-results-overhaul/assistant-390.png) |
| Generated cardiovascular PDF page | [PDF render](screenshots/final-model-results-overhaul/report-cardiovascular.png) |
| Generated diabetes PDF page | [PDF render](screenshots/final-model-results-overhaul/report-diabetes.png) |
| Generated kidney PDF page | [PDF render](screenshots/final-model-results-overhaul/report-kidney.png) |

The real MRI viewer and MRI PDF screenshots are retained in the ignored local Playwright output because they contain a sample medical image; they were not copied into the Git branch. Local files: `frontend/test-results/phase09-authenticated-pati-497d7-sessment-and-workspace-APIs/mri-viewer.png`, `mri-viewer-390.png`, and `brain-report-page.png`. The actual downloaded `brain-report.pdf` is alongside them.

## Verification

- Backend: `.venv-training\Scripts\python.exe -m pytest tests -q` — **143 passed**.
- Frontend: `cmd /c npm run test -- --reporter=dot` — **46 passed across 8 files**.
- Production build: `cmd /c npm run build` — **passed**.
- Chromium E2E: `MDDS_E2E_BACKEND_PORT=5100 MDDS_E2E_FRONTEND_PORT=5174 npm run test:e2e` — **3 passed**. This exercised real heart, diabetes, kidney, and MRI inference; private MRI asset reads; all four report downloads; history; assistant rail absence; and unsupported colorful MRI upload rejection.
- PDF inspection: the four PDFs downloaded through the browser were opened and rendered with PyMuPDF. Each has one page, a page number, and no blank or clipped page. Diabetes PDF text extraction confirmed the excluded demographic labels are absent.
- `git diff --check` — **passed**.

The local E2E assistant environment reports `configured_unverified`; its chat endpoint returned HTTP 503 in the expected unavailable-provider test. Assistant visual/layout behavior and truthful unavailable handling were verified, but a live external-provider answer could not be tested in this environment.

## Files and commits

Main implementation files: `app/services/prediction/selected_assessment_service.py`, `app/services/prediction/brain_assessment_service.py`, `app/services/report/report_service.py`, `frontend/src/pages/AssessmentPages.jsx`, `frontend/src/pages/BrainPages.jsx`, `frontend/src/pages/AssistantPage.jsx`, `frontend/src/styles.css`, and their backend/frontend tests plus `frontend/e2e/phase09.spec.js`.

| Commit | Purpose |
|---|---|
| `fdf70aa` | Validate model output mapping and empty MRI masks |
| `5882330` | Simplify model result screens and MRI states |
| `59017ab` | Redesign assessment PDF reports |
| `946bb85` | Remove Assistant rail and verify browser/report flows |

## Limitations

- Frozen models remain unchanged; the audit corrects output interpretation and display but does not establish clinical calibration or diagnostic validity.
- The assistant provider was unavailable in the E2E environment, as noted above.
- MRI screenshots containing a sample scan are local ignored artifacts and are intentionally not committed.
