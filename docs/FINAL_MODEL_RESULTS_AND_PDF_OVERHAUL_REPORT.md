# MDDS 2.0 — Model Results, MRI Reliability, and Patient-Friendly Outputs

**Verification date:** 1 December 2026
**Branch:** `feature/brain-reliability-medical-assistant`
**Implementation HEAD before evidence:** `d4cf48a`

## Summary

The result screens, workspace summaries, assistant context, and generated reports now use a shared, module-specific patient interpretation. The primary result view emphasizes the finding, a plain-language explanation, and a practical next step. Kidney input summaries no longer expose source-unit placeholders. The frozen tabular models and their input schemas were not changed.

MRI outputs have conservative quality checks, selective prediction, and explicit classification/segmentation disagreement states. This reduces confident presentation when evidence is inconclusive; it does not establish general-purpose MRI OOD detection or clinical validity.

## Model-output audit

| Module | Verified meaning and display behavior | Changes to inference |
|---|---|---|
| Cardiovascular | A dataset screening label is described as a heart-health pattern for review. It is not described as 10-year risk. The result view does not show the raw score or SHAP values. | Existing artifact, feature order, preprocessing, and threshold retained. |
| Diabetes | The selected model's self-reported survey target is described as a diabetes-related screening pattern. Results do not claim a laboratory diagnosis. The recorded general-health code is translated to its documented phrase (for example, `3` to “Good”); out-of-range legacy codes are omitted. | Existing artifact, input schema, preprocessing, and threshold retained. |
| Kidney | The binary CKD screening output is described as a kidney-health pattern for review. No CKD stage, eGFR, kidney function estimate, or missing laboratory result is inferred. Unknown units are omitted rather than guessed, and the untranslatable albumin category is omitted from patient summaries. | Existing artifact, input schema, preprocessing, and threshold retained. |
| Brain MRI | The four manifest classes and their order are checked against the selected classifier output. The 2D classification, segmentation mask, and Grad-CAM remain distinct outputs. An empty mask does not mean disease is absent; a non-empty overlay is a visual aid, not confirmation. | No model weights were retrained or replaced. Calibration/acceptance metadata was added to the selected classifier manifest. |

Existing tabular inference fixtures and response validation cover feature ordering, class mapping, score range/normalization, thresholds, and saved result interpretation. This pass did not retrain or re-evaluate the cardiovascular, diabetes, or kidney models.

## MRI reliability and uncertainty

- Existing image decoding and suitability checks reject obvious blank/low-quality inputs and colorful poster/screenshot-like assets before inference; the upload route returns HTTP 415 for a clearly unsupported colorful PNG.
- The reported 554 × 554 case (pituitary score 0.972 with an empty mask) is handled as inconclusive/disagreement when the scan source is unavailable. It must not be presented as a confident tumor finding. The original image was not available to reproduce that exact case; automated regression tests cover the high-classification/empty-segmentation behavior.
- Classifier preprocessing was audited: RGB, bilinear resize to 260 × 260, and ImageNet mean/std normalization. The manifest mapping is `glioma`, `meningioma`, `no_tumor`, `pituitary` for indices 0–3.
- Temperature scaling was fit on the existing BRISC validation split (`T = 1.884336`). The selective acceptance threshold is `0.993997`, selected on validation for the highest coverage meeting the specified validation accuracy rule. This score is not a clinical probability.
- On the 703-item validation split, accuracy remained 0.9957; NLL changed from 0.0388 to 0.0269 and 15-bin ECE from 0.00478 to 0.00227. Selective coverage was 87.8%, with 100% accuracy among accepted items.
- On the 984-item duplicate-clean test split, accuracy remained 0.9522; NLL changed from 0.2524 to 0.1566 and ECE from 0.0369 to 0.0246. Selective coverage was 81.8%, with 99.38% accuracy among accepted items.
- These are dataset-split results only. Trustworthy patient IDs were unavailable, patient-level independence is not established, and the test split is not external or clinical validation. Temperature scaling is not an OOD detector. No representative CT, X-ray, photograph, screenshot, or unsupported-anatomy corpus was available to validate general input-domain detection; no claim of reliable general OOD detection is made.
- The model checkpoint was not changed. Its SHA-256 remains `5cd851bac9cbc14d81b45827ca4c6f8b856e24a253d5847040461a6fd38f6bc7`.

## Patient-facing presentation and PDFs

A canonical server interpretation is attached to current and legacy assessment records and is reused by result views, dashboard/history summaries, reports, and assistant retrieval. It contains a state, main finding, short meaning, relevant next steps, and an optional note. Client fallback wording follows the same safeguards for older records.

The result screens prioritize the finding and its everyday meaning; raw model scores, thresholds, SHAP values, dataset metadata, and training statistics are not the primary patient presentation. MRI keeps the original image and working viewer controls while presenting classification, attention, and segmentation evidence separately.

All four PDF reports were downloaded through the authenticated application workflow and inspected from the generated files. Cardiovascular, diabetes, and kidney reports each fit on one page with a finding, meaning, next step, and selected recorded values. The MRI report includes the original scan, image-attention view, and segmentation overlay with concise limitations. The images preserve their aspect ratios. Text extraction confirmed one page per report and no ROC-AUC, SHAP, dataset, model-score, or threshold copy in the report text.

The final Kidney result summary uses concise labels (for example, “Blood pressure” and “Serum creatinine”), retains supported recorded values without inventing units, and omits the source albumin category. The source-unit placeholders are filtered from patient-facing labels and values. The Diabetes summary translates the documented `GenHlth` scale into words instead of exposing the category number.

The source [UCI CKD data dictionary](https://archive.ics.uci.edu/dataset/336/chronic) describes `al` as a nominal feature with codes 0–5 but does not assign patient-readable meanings to each code. The app therefore omits that feature from patient-facing result summaries, PDFs, and assistant context rather than guessing.

## Medical Assistant behavior and privacy

- A backend medical-domain guard handles health questions and ordinary greetings while rejecting unrelated requests and prompt-injection attempts before provider generation.
- The bounded flow classifies the request, retrieves a matching assessment when requested, uses the canonical patient interpretation and relevant structured inputs, retrieves MedlinePlus/DailyMed material when appropriate, validates the response shape, and returns a concise patient-oriented answer.
- Assessment retrieval is authenticated and owner-scoped, supports latest-by-type and explicit assessment IDs, and reports when context is absent or ambiguous. It does not send raw MRI image bytes to the assistant.
- Assessment context is shared only when saved context consent and in-chat opt-in are both active. Conversation history is limited to six recent turns; revoking saved consent clears persisted assistant history under the existing privacy behavior.
- Assistant context translates the documented Diabetes general-health code and excludes the CKD albumin category whose code mapping is unavailable.
- Automated tests cover scope refusal, retrieval, grounding, ownership, consent, and context revocation.
- **Live provider status:** no usable Groq/API credential was present in the E2E environment. The real chat request returned HTTP 503 and the UI showed the unavailable state. The status handling is verified; a live generated assistant answer and live external-source retrieval were not verified. No claim of live-provider completion is made.

## Verification

| Check | Result |
|---|---|
| Backend suite | 164 passed (`.venv-training\Scripts\python.exe -m pytest tests -q`) |
| Frontend unit suite | 53 passed across 8 files (`cmd /c npm run test -- --reporter=dot`) |
| Production frontend build | Passed (`cmd /c npm run build`, Vite transformed 2,705 modules) |
| Real-API Chromium E2E | 3 passed: authenticated real assessments/workspace and report downloads; colorful MRI upload rejected with HTTP 415; assistant correctly handled an unavailable provider with HTTP 503 |
| Responsive browser checks | E2E reviewed 1440 × 900, 1280 × 800, 1024 × 768, 768 × 900, and 390 × 844 layouts |
| Patient-facing input summaries | Component and service tests verify Diabetes `GenHlth` wording, omission of unsupported legacy codes, and omission of CKD `al` category from results, reports, and assistant context |
| PDF inspection | Four actual downloaded PDFs, one page each; text extraction and visual rendering checked, including MRI imagery |
| Diff hygiene | `git diff --check` passed before implementation commit; final docs/screenshots are pending the evidence commit |

## Screenshots and generated evidence

Committed screenshots are in [`docs/screenshots/final-model-results-overhaul/`](screenshots/final-model-results-overhaul/):

- Results: `heart-result-1440x900.png`, `heart-result-390.png`, `heart-result-dark-1440x900.png`, `diabetes-result-1440x900.png`, `diabetes-result-390.png`, `kidney-result-1440x900.png`, `kidney-result-390.png`.
- Assistant: `assistant-initial-1440x900.png`, `assistant-dark-1440x900.png`, `assistant-390.png`, `assistant-provider-unavailable-1440x900.png`.
- MRI unsupported upload: `brain-unsupported-input-1440x900.png`.
- Generated tabular PDFs: `report-cardiovascular.png`, `report-diabetes.png`, and `report-kidney.png`. The MRI PDF render remains local because it contains a medical image: `%TEMP%\\mdds-final-report-render\\brain-report.png`.

MRI viewer captures and the downloaded MRI PDF contain a medical image and remain in the ignored local Playwright output, not in Git: `frontend/test-results/phase09-authenticated-pati-497d7-sessment-and-workspace-APIs/mri-viewer.png`, `mri-viewer-390.png`, and `brain-report.pdf`.

## Commits

Branch: `feature/brain-reliability-medical-assistant` (not pushed or merged).

| Commit | Purpose |
|---|---|
| `6f42653` | Patient-friendly model result views |
| `eb2e964` | Patient-friendly generated PDF reports |
| `362cfeb` | Real API result/report E2E coverage |
| `71fc825` | Canonical patient interpretations |
| `8a17d7a` | MRI uncertainty and abstention |
| `b8503b0` | Bounded assistant assessment retrieval |
| `e0a0fc3` | Clear assistant history on consent revocation |
| `2478dfb` | Clarify legacy result summaries |
| `4bfdda6` | Remove unverified Kidney unit labels and add regression test |
| `73d792b` | Omit untranslated Kidney albumin category from patient PDFs |
| `8e30f39` | Translate Diabetes and omit untranslated Kidney codes in assistant context |
| `d4cf48a` | Translate coded patient inputs in result summaries |

The supplied `MDDS_UI_Screens.pdf` and `mdds-prototype.zip` remain untouched and untracked. This report and updated screenshot evidence are included in the final documentation commit; its SHA is stated in the delivery summary.

## Remaining limitations

1. MRI input checks are conservative rejection/quality checks, not a scientifically validated general OOD detector; representative negatives and unsupported anatomical coverage data are still needed.
2. Calibration is limited to the available BRISC split and is neither patient-independent nor externally/clinically validated. Displayed scores are not patient probabilities.
3. The originally reported 554 × 554 MRI file was not available for exact reproduction; behavior is tested using the classifier/empty-mask disagreement state.
4. The live Groq/API path and live medical-source retrieval could not be tested without provider credentials.
5. No model was retrained; tabular model performance and clinical validity were not re-established in this pass.
