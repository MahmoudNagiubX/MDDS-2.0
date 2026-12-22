# MDDS 2.0 Assistant, Validation, and Workspace Motion Refinement

## Scope Summary

Bounded refinement across the assistant availability UX, assistant layout/prompt clarity, internal workspace motion & atmosphere, and frontend/backend tabular input validation — preserving landing/public design, frozen model artifacts and thresholds, auth/session/consent gates, MRI privacy handling, report/history/profile APIs, and existing architecture.

## Implemented Changes

### 1. Truthful Assistant Availability UX
- Updated [`frontend/src/pages/AssistantPage.jsx`](../frontend/src/pages/AssistantPage.jsx) so `/api/ready` HTTP `503` responses (caused by degraded/unloaded ML models) preserve `ApiError.details` instead of collapsing all non-2xx readiness errors into unavailable.
- Decoupled `/api/patient/profile` and `/api/ready` loading so a degraded readiness status does not drop profile/consent state.
- Replaced readiness badge wording in `resolveAvailability()`:
  - Pending load: `Checking status`
  - `medical_assistant === "configured_unverified"`: `Configured · ready to try` (with tooltip clarifying live verification happens on send; no fabricated upstream health claim)
  - `medical_assistant === "ready"` / `"available"`: `Available`
  - `medical_assistant === "unavailable"`: `Not configured`
  - Network/readiness fetch failures without explicit `medical_assistant`: `Status unknown`
- Preserved structured `service_unavailable` responses from `/api/assistant/chat` (including HTTP `503` / `429`) and rendered an in-turn `Retry` action on the latest transient unavailable turn when availability is not explicitly `unavailable`.
- Updated [`frontend/src/components/common.jsx`](../frontend/src/components/common.jsx) `StatusBadge` to forward `className` and DOM props such as `title`.

### 2. Assistant UI & Prompt Refinement
- Refined [`frontend/src/styles.css`](../frontend/src/styles.css) and [`frontend/src/pages/AssistantPage.jsx`](../frontend/src/pages/AssistantPage.jsx) for clearer hierarchy and breathing room: calmer message list spacing (`assistant-message-list`), concise welcome subcopy, sleeker starter chips with explicit dark-theme contrast, a single-row initial composer dock (`rows="1"`), softer `assistant-side-card` borders/elevation, and sentence-case status badge typography.
- Tightened [`app/services/chatbot/prompts.py`](../app/services/chatbot/prompts.py) (`MEDICAL_AGENT_SYSTEM_PROMPT` and `FINAL_RESPONSE_PROMPT`) to encourage 1–3 sentence summaries and 2–4 scannable non-repetitive bullets while retaining the exact JSON response schema, source-ID citation rules, urgent symptom escalation, and untrusted-data protections.

### 3. Restored Internal Motion & Workspace Atmospheric Background
- Added `NeuralPulseAtmosphere` (`data-testid="neural-atmosphere"`) in [`frontend/src/components/HeartbeatVisual.jsx`](../frontend/src/components/HeartbeatVisual.jsx) reusing `useDocumentVisible` and GPU-composited Motion `useTransform` values, non-blocking pointer layer (`pointer-events: none`), paused when `prefers-reduced-motion: reduce` is active or `document.visibilityState !== 'visible'`.
- Scoped `NeuralPulseAtmosphere` across internal screens without duplicating layers or touching landing page files or `BrainViewer` canvas/controls:
  - [`frontend/src/components/AppShell.jsx`](../frontend/src/components/AppShell.jsx): `variant="workspace"` behind `.workspace-content` on shared routes, suppressed on `/assistant`, `/assessments/brain`, and `/assessments/brain/*` so routes with dedicated atmospheres or the MRI viewer do not render a duplicate workspace mesh.
  - [`frontend/src/pages/AssistantPage.jsx`](../frontend/src/pages/AssistantPage.jsx): `variant="assistant"` with welcome icon pulse when configured and reduced-motion off.
  - [`frontend/src/pages/BrainPages.jsx`](../frontend/src/pages/BrainPages.jsx): `variant="brain"` alongside `HeartbeatAtmosphere subtle` and `BannerOrganMotion` on `BrainUpload` (softening Brain upload banner ECG overlay and suppressing its duplicate `.ecg-pointer-glow`; keeping `BrainViewer` free of overlay atmospheres).
  - [`frontend/src/pages/DashboardPage.jsx`](../frontend/src/pages/DashboardPage.jsx): reused `HeartbeatAtmosphere subtle` and `BannerOrganMotion active` on the `.organ-stage` cardiovascular card.
- Scoped restrained light-mode white/ice + crimson/wine/lavender `--workspace-bg`, deepened dark-mode indigo/wine depth, and low-opacity `--neural-*` tokens in [`frontend/src/styles/tokens.css`](../frontend/src/styles/tokens.css) and [`frontend/src/styles.css`](../frontend/src/styles.css) without modifying `--hero-wash` or landing hero rules.

### 4. Tightened Tabular Input Validation (Backend + Frontend)
- Updated [`app/services/prediction/selected_assessment_service.py`](../app/services/prediction/selected_assessment_service.py) before `self.models.get_catboost()` inference:
  - **Heart (`cardiovascular`)**: enforced derived `bmi` plausibility (`CARDIOVASCULAR_BMI_BOUNDS = (12.0, 80.0)` kg/m^2) alongside existing age/height/weight/BP bounds and `ap_lo <= ap_hi`; exposed `derived_constraints.bmi` (`12..80 kg/m^2`) in `input_schema()`.
  - **Diabetes**: enforced integer bands/values across all 21 BRFSS features via `DIABETES_INTEGER_RANGES` (`BMI`: `12..98`, `GenHlth`: `1..5`, `MentHlth`/`PhysHlth`: `0..30`, `Age`: `1..13` ordered age band, `Education`: `1..6`, `Income`: `1..8`) and surfaced `"integer": True` in `input_schema()`.
  - **Kidney**: added broad defensible numeric bounds (`KIDNEY_NUMERIC_BOUNDS`: `age` `0..120`, `bp` `20..300`, `bgr` `10..1500`, `bu` `0.5..500`, `sc` `0.1..100`, `sod` `80..220`, `pot` `1..20`, `hemo` `1..30`, `pcv` `5..80`, `wc` `100..500000`, `rc` `0.5..15`), rejected bool/dict/list categorical values, preserved missingness (`__MISSING__` / `NaN`), preserved minimum `12`-observed policy, and exposed bounds in `input_schema()` with `"unit": "not specified by verified source"` for unverified lab units.
  - **Brain MRI**: retained the 7 MiB upload limit and real inference flow; the real API guard rejects an obviously unsupported colorful PNG with HTTP `415` before classification, and the upload page shows a concise unsupported-image message. The valid MRI inference, Grad-CAM, segmentation, and private asset paths remain intact.
- Mirrored backend validation in [`frontend/src/pages/AssessmentPages.jsx`](../frontend/src/pages/AssessmentPages.jsx):
  - Fixed diabetes `BMI` to require whole numbers matching backend `constraints.integer` (`Enter a whole number.`).
  - Added cardiovascular cross-field validation (`getCardioCrossFieldErrors`) catching `ap_lo > ap_hi` and implausible derived BMI against `schema.derived_constraints.bmi`, with live clearing inside `update()`.

### 5. Automated Tests & E2E Screenshots Updated
- Backend: [`tests/test_selected_assessment_service.py`](../tests/test_selected_assessment_service.py), [`tests/test_phase08_api.py`](../tests/test_phase08_api.py), [`tests/test_medical_response_schema.py`](../tests/test_medical_response_schema.py).
- Frontend Vitest & E2E: [`frontend/src/pages/Milestone5Workspace.test.jsx`](../frontend/src/pages/Milestone5Workspace.test.jsx), [`frontend/src/pages/AssessmentPages.test.jsx`](../frontend/src/pages/AssessmentPages.test.jsx), [`frontend/src/pages/BrainPages.test.jsx`](../frontend/src/pages/BrainPages.test.jsx), [`frontend/src/pages/Milestone2Workspace.test.jsx`](../frontend/src/pages/Milestone2Workspace.test.jsx), [`frontend/e2e/phase09.spec.js`](../frontend/e2e/phase09.spec.js):
  - Fixed the E2E screenshot sequence (`assistant-unavailable.png`, `assistant-dark.png`, desktop dark `dashboard-dark.png`, light mobile `dashboard-mobile.png`), waiting for the `/api/assistant/chat` response card and theme transition before capturing Assistant, closing if needed and asserting `aria-expanded="false"`, no `.sidebar-open`, `visibility: hidden`, and off-screen bounding box after shrinking to `390×844` so `.sidebar`'s `220ms` desktop-to-mobile CSS transition finishes before `dashboard-mobile.png`.
  - Added a dedicated browser-level Playwright test stubbing only `/api/ready` (`503`, `medical_assistant: "configured_unverified"`) while preserving actual `/api/assistant/chat` and auth/profile API calls alongside the existing no-key E2E test.

## Verification Results

All frontend checks, `test_phase09_frontend_serving.py`, and `git diff --check` ran after the final edits (Python product code was unchanged since the earlier full backend passes):

| Check | Command | Observed Result |
| --- | --- | --- |
| Python syntax check (backend unaltered after polish) | `.\.venv-training\Scripts\python.exe -m compileall -q app tests` | Passed (`exit 0`) |
| Backend unit/API tests (`.venv`, unaltered after polish) | `.\.venv\Scripts\python.exe -m pytest -q -rs` | `128 passed, 4 skipped in 18.39s` (4 skipped modules require `torch`/`catboost`: `test_brain_data_loaders.py`, `test_brain_training_datasets.py`, `test_gradcam_smoke.py`, `test_tabular_model_serialization.py`) |
| Full backend + ML suite (`.venv-training`, unaltered after polish) | `.\.venv-training\Scripts\python.exe -m pytest -q -rs` | `136 passed in 34.16s` (`0` skipped) |
| Frontend serving test after latest Vite build | `.\.venv\Scripts\python.exe -m pytest tests/test_phase09_frontend_serving.py -q` | `2 passed in 1.91s` (`app/ui/react_dist/`) |
| Frontend Vitest unit/component suite | `Set-Location frontend; npm.cmd test -- --reporter=verbose` | `7 passed (7)` files, `39 passed (39)` tests (`8.08s`) |
| Frontend production build | `Set-Location frontend; npm.cmd run build` | Built `../app/ui/react_dist/` cleanly in `1.18s` |
| Browser E2E suite (Playwright Chromium) | `$env:MDDS_E2E_BACKEND_PORT='5055'; $env:MDDS_E2E_FRONTEND_PORT='5179'; Set-Location frontend; npm.cmd run test:e2e` | `3 passed (1.0m)` against isolated Flask (`5055`) + Vite (`5179`) servers (`GROQ_API_KEY` removed in `scripts/phase09_browser_test_server.py`) |
| Diff hygiene | `git diff --check` | Passed (`exit 0`, no whitespace/conflict issues) |

## Notes & Known Limitations
- Port `5000` was already occupied by an external process on this workstation, so Playwright E2E ran against isolated test servers on ports `5055` and `5179` using the built-in `MDDS_E2E_BACKEND_PORT` and `MDDS_E2E_FRONTEND_PORT` environment variables.
- Codex independently reviewed the configured-assistant, light/dark workspace, mobile dashboard, cardiovascular form/result, and unsupported-MRI screenshots. Captures are listed below.
- Live upstream Groq completion depends on network connectivity and a valid `GROQ_API_KEY` at request time; readiness checks configuration presence only (`configured_unverified`, `medical_assistant_live_verified: false`).

## Independent Codex Review and Final Evidence

The latest implementation was independently reviewed on 30 November 2026. No backend routes, payload contracts, model artifacts, thresholds, preprocessing, SHAP/Grad-CAM/segmentation inference, authentication, consent, or private MRI asset handling were changed.

### Independent verification

- Backend and API suite: 136 passed.
- Frontend component suite: 39 passed across 7 files.
- Production Vite build: passed.
- Frontend serving checks: 2 passed.
- Playwright Chromium E2E: 3 passed against isolated Flask and Vite servers. This covered the real assessment APIs and outputs, report/history flows, MRI viewer assets, the real unsupported-image HTTP 415 guard, no-key assistant behavior, the configured-unverified readiness state, theme states, and mobile navigation.
- The latest Playwright rerun used ports `5062` and `5181` because the default backend port `5000` was occupied; no unrelated process was stopped.
- `git diff --check`: passed.

The browser E2E harness intentionally removes `GROQ_API_KEY`; therefore it verifies that a configured-unverified readiness response is displayed truthfully and exercises the real chat endpoint's unconfigured response, but does not verify a live Groq completion. No key value was read or recorded.

### Reviewed screenshots

- [Assistant, configured-unverified state](screenshots/assistant-validation-pass/assistant-configured.png)
- [Assistant, dark theme](screenshots/assistant-validation-pass/assistant-dark.png)
- [Dashboard, dark theme](screenshots/assistant-validation-pass/dashboard-dark.png)
- [Dashboard, mobile layout](screenshots/assistant-validation-pass/dashboard-mobile.png)
- [Heart assessment with pointer-responsive atmosphere](screenshots/assistant-validation-pass/heart-assessment-pointer.png)
- [Heart result](screenshots/assistant-validation-pass/heart-result.png)
- [Brain MRI unsupported-image validation](screenshots/assistant-validation-pass/brain-unsupported-input.png)

### Git publication

- Branch: `feature/assistant-validation-background-pass`
- Repository: `https://github.com/MahmoudNagiubX/MDDS-2.0`
- Branch URL: [feature/assistant-validation-background-pass](https://github.com/MahmoudNagiubX/MDDS-2.0/tree/feature/assistant-validation-background-pass)
- Push completed to `origin`; the local branch tracks `origin/feature/assistant-validation-background-pass`.
- Reviewed implementation commits:
  - `9ba12e7106f45dd84e1d2b11e89a2987366d63bf` — assistant readiness and UX.
  - `cde1e85f57074527f0217ee9799022667834f888` — internal neural atmosphere and theme depth.
  - `a5e12c61ed133862ab34376b1f40abf2deeb346d` — server/client assessment validation.
  - `56bbcd1986ff1d2d8a1739fe6b2d761d2bd0c227` — browser E2E coverage and screenshot checks.
