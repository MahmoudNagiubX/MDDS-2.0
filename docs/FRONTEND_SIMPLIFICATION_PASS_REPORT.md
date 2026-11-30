# MDDS 2.0 Frontend Simplification Pass

## Status

The focused simplification pass is implemented and pushed on `feature/frontend-simplification-pass`. Core form, MRI guard, API, theme, and responsive checks pass. One motion acceptance item remains open: the cardiovascular banner displays the ECG atmosphere but does not currently respond to pointer movement after its asynchronous schema load. I found the cause during independent browser review. Antigravity could not apply the bounded correction because both the requested XHigh model and the approved High fallback returned the CLI quota error; I did not switch implementers.

## What changed

- Reduced repeated MRI upload and result explanations. The upload page keeps a short supported-domain note and a concise privacy reminder; the viewer side panel keeps a short next step.
- Replaced the unsupported MRI upload warning with a compact crimson inline error. The updated warning tokens use wine and muted palette surfaces; no yellow or gold warning surfaces remain in the reviewed screens.
- Reworked Diabetes and Kidney into progressive forms: Diabetes has Profile, Health history, and Lifestyle & access steps; Kidney has Profile & vitals, Urine tests, Blood tests, and Medical history steps.
- Refined the pancreas illustration with a softer curved silhouette, layered shading, lobes, and ducts.
- Added a restrained SVG ECG atmosphere and pointer parallax to the Brain MRI banner, plus pulse and parallax treatments for the landing hero and module art. Reduced-motion and hidden-tab behavior are preserved. Landing and Brain MRI pointer movement were verified in Chromium. The cardiovascular atmosphere renders, but its pointer listener is not attached after schema loading; see **Remaining issue**.
- Added depth to dark-theme workspace, panel, sidebar, border, and shadow tokens using the existing indigo, wine, and lavender palette.
- Fixed React DOM reuse between the final-step submit button and the preceding Next button by assigning distinct keys. The real Kidney flow then advanced without premature submission.

## MRI unsupported-input guard

The Flask upload path now applies a deterministic image-domain heuristic during image decoding, before model metadata or inference is accessed. It rejects obvious poster/UI/photo-like inputs using aspect ratio, color-channel spread, grayscale range and luminance, border/center structure, texture, histogram concentration, edge orientation, and gradient checks. Rejected uploads return HTTP 415 with the concise message “This file does not appear to be a supported 2D brain MRI slice.” A browser test confirmed a colorful synthetic PNG stays on the upload page and does not produce a classification. A spy-manager unit test confirmed rejected content does not load model metadata or weights.

The actual classifier, preprocessing, thresholds, class mapping, Grad-CAM, and segmentation pipeline were not changed. A real local BRISC sample completed inference and returned the original, Grad-CAM, mask, and segmentation-overlay assets. All 6,000 local BRISC classification samples passed the heuristic audit. This remains a lightweight heuristic, not a semantic out-of-distribution detector: unusual valid MRI slices may be rejected, while grayscale non-MRI images with similar intensity and texture patterns may pass.

## Model input fields retained

No inputs were removed because every displayed field is part of the selected inference schema.

- **Diabetes — 21 fields:** `Sex`, `Age`, `BMI`, `Education`, `Income`; `HighBP`, `HighChol`, `CholCheck`, `Stroke`, `HeartDiseaseorAttack`, `DiffWalk`, `GenHlth`, `MentHlth`, `PhysHlth`; `Smoker`, `PhysActivity`, `Fruits`, `Veggies`, `HvyAlcoholConsump`, `AnyHealthcare`, `NoDocbcCost`. These remain grouped into three steps without changing model meaning or payloads.
- **Kidney — 24 fields:** `age`, `bp`; `sg`, `al`, `su`, `rbc`, `pc`, `pcc`, `ba`; `sc`, `bu`, `hemo`, `bgr`, `sod`, `pot`, `pcv`, `wc`, `rc`; `htn`, `dm`, `cad`, `appet`, `pe`, `ane`. All are consumed by the selected CatBoost schema. Unknown values remain blank/null, and the existing minimum of 12 observed values is unchanged.

## Verification

- Frontend unit suite: **35 passed** across 7 files.
- Production Vite build: **passed**.
- MRI upload backend tests: **14 passed**.
- Full real-API browser workflow: **2 passed**, including Heart, Diabetes, Kidney, real MRI assets, history/report downloads, authentication, and the unsupported colorful-image 415 path.
- Responsive route checks: no horizontal overflow at 1280, 1024, 768, and 390 pixels. Dashboard geometry was also checked at 1440 pixels. Light and dark dashboards and assistant pages were captured.
- Landing page: captured at 1440 × 900 as a one-viewport composition. Its pointer response was verified. Brain MRI banner pointer response was verified. The cardiovascular pointer response check exposed the remaining issue above.
- `git diff --check`: passed before the implementation commit.

The assistant screenshots were taken with the isolated browser test server, where the optional assistant provider is not configured; its unavailable state is expected in that test environment and is not evidence of a production API failure.

## Screenshots

The real MRI viewer capture masks the image canvas; no raw MRI screenshot is included.

| Screen | Evidence |
| --- | --- |
| Landing, 1440 × 900 | [landing-pointer-responsive.png](frontend-simplification-screenshots/landing-pointer-responsive.png) |
| Dashboard, light and dark | [dashboard-light.png](frontend-simplification-screenshots/dashboard-light.png), [dashboard-dark.png](frontend-simplification-screenshots/dashboard-dark.png) |
| Dashboard, responsive widths | [1280](frontend-simplification-screenshots/dashboard-1280.png), [1024](frontend-simplification-screenshots/dashboard-1024.png), [768](frontend-simplification-screenshots/dashboard-768.png), [390](frontend-simplification-screenshots/dashboard-390.png) |
| Cardiovascular assessment | [heart-assessment-motion.png](frontend-simplification-screenshots/heart-assessment-motion.png) |
| Diabetes workflow and result | [step 1](frontend-simplification-screenshots/diabetes-step-1.png), [step 2](frontend-simplification-screenshots/diabetes-step-2.png), [step 3](frontend-simplification-screenshots/diabetes-step-3.png), [result](frontend-simplification-screenshots/diabetes-result.png) |
| Kidney workflow and result | [step 1](frontend-simplification-screenshots/kidney-step-1.png), [step 2](frontend-simplification-screenshots/kidney-step-2.png), [step 3](frontend-simplification-screenshots/kidney-step-3.png), [step 4](frontend-simplification-screenshots/kidney-step-4.png), [result](frontend-simplification-screenshots/kidney-result.png) |
| Brain MRI upload and rejection | [upload](frontend-simplification-screenshots/brain-upload-light.png), [unsupported input](frontend-simplification-screenshots/brain-unsupported-input.png) |
| MRI viewer, image masked | [mri-viewer-layout-masked.png](frontend-simplification-screenshots/mri-viewer-layout-masked.png) |
| Assistant, light and dark | [assistant-light.png](frontend-simplification-screenshots/assistant-light.png), [assistant-dark.png](frontend-simplification-screenshots/assistant-dark.png) |
| History and profile | [history-light.png](frontend-simplification-screenshots/history-light.png), [profile-light.png](frontend-simplification-screenshots/profile-light.png) |

## Delegation, branch, and commits

Antigravity CLI was verified with `agy --help` and `agy models`. `gemini-4-hydrogen-xhigh` was used for the main implementation. After the pointer gap was independently found, the targeted XHigh correction and the explicitly approved `gemini-4-hydrogen-high` fallback were both blocked by the same individual quota error. No third model was used.

Branch: [`feature/frontend-simplification-pass`](https://github.com/MahmoudNagiubX/MDDS-2.0/tree/feature/frontend-simplification-pass)

Implementation commits:

- `0f9a2a8f4d75835626e3e21d4f4db581ddfc4a5b` — `feat(frontend): simplify screening workflows`
- `d7cc25f9da12edae4a48620142f2e544bd3516ce` — `fix(brain): reject unsupported MRI images`
- `80f097c357ed5b9cf53a2eb75d19be2575843d14` — `feat(frontend): polish assessment flows and motion`

## Remaining issue

The assessment schema loads asynchronously, but the cardiovascular component's pointer hook first runs while its banner ref is still null. The hook effect does not rerun when the banner later mounts, so the cardiovascular ECG stays static under pointer movement. Landing and Brain MRI pointer movement work. The fix is limited to reattaching the existing pointer tracking when the banner mounts; no API or model change is needed. It remains open until Antigravity quota resets or the user authorizes a different implementation path.
