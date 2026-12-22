# MDDS 2.0 API Contracts — Phase 08

This document describes the Flask JSON and private-file endpoints currently implemented for the Phase 09 React client. The application uses same-origin Flask sessions. It does not enable credentialed cross-origin CORS.

All example values below are illustrative. The authoritative feature requirements are returned by `GET /api/assessment-schemas` and are also recorded in the local training schemas.

## Authentication, Session, and CSRF

Obtain a CSRF token before sending a state-changing request:

```http
GET /api/auth/csrf-token
```

The response is `{"csrf_token":"..."}`. Send it in `X-CSRFToken` with the same-origin session cookie. The assistant also retains its compatible token route, `GET /api/assistant/csrf-token`. CSRF protection is enabled; do not disable it for the React client.

| Method and path | Auth | CSRF | Request | Success |
|---|---|---|---|---|
| `GET /api/auth/me` | Yes | No | — | `{status, user}`; password hash is never returned. |
| `POST /api/auth/register` | No | Yes | JSON `{username, email, password}` | `201`, `{status, user}`. |
| `POST /api/auth/login` | No | Yes | JSON `{identifier, password}` | `200`, `{status, user}`; starts the session. |
| `POST /api/auth/logout` | Session may be absent | Yes | — | `200`, `{status}`; clears the session. |

Registration, login, and logout use the existing password-hash and session implementation. Errors do not reveal whether a submitted email or username exists beyond the registration rejection response.

## Patient Workspace

| Method and path | Auth | CSRF | Purpose |
|---|---|---|---|
| `GET /api/patient/profile` | Yes | No | Read this user's profile; a new account returns an empty profile. |
| `PATCH /api/patient/profile` | Yes | Yes | Update supported profile fields. |
| `DELETE /api/patient/profile` | Yes | Yes | Clear the profile and turn saved assistant-context consent off. Assessments remain. |
| `GET /api/patient/dashboard` | Yes | No | Return real profile completion, counts, recent results, and latest saved cardiovascular measurements. |
| `DELETE /api/patient/chat-history` | Yes | Yes | Delete this user's assistant chat history. |

Profile fields are optional: `date_of_birth` (`YYYY-MM-DD`), `sex` (`female`, `male`, `intersex`, `prefer_not_to_say`), `height_cm`, `weight_kg`, string arrays `medical_conditions`, `known_allergies`, `current_medications`, `family_history`, `smoking_status` (`never`, `former`, `current`, `unknown`), `physical_activity` (`low`, `moderate`, `high`, `unknown`), and boolean `assistant_context_consent`. Unknown fields and invalid ranges are rejected. Clearing a profile does not delete assessments; assessment deletion is separate.

Assistant context sharing requires both the saved consent flag and the user's `use_patient_context: true` choice on that chat request. Only the authenticated session determines the user. MRI assets are not sent to the assistant provider.

## Assessment Schemas and Model Requests

```http
GET /api/assessment-schemas
```

This returns the currently accepted feature fields, labels, input types, units, required flags, categories, constraints, and missing-value policies for cardiovascular, diabetes/prediabetes, kidney, and brain MRI assessments. The brain schema also returns its verified class mapping, image limits, preprocessing sizes, normalization, and segmentation threshold.

| Method and path | Auth | CSRF | Request |
|---|---|---|---|
| `POST /api/assessments/heart` | Yes | Yes | JSON with the 11 source fields: `age_years`, `gender`, `height`, `weight`, `ap_hi`, `ap_lo`, `cholesterol`, `gluc`, `smoke`, `alco`, `active`. BMI and pulse pressure are derived server-side. |
| `POST /api/assessments/diabetes` | Yes | Yes | JSON with the 21 feature names in the schema; the `Age` field is an ordered source age band, not years. |
| `POST /api/assessments/kidney` | Yes | Yes | JSON with the 24 feature names; nullable/missing fields follow the schema. At least 12 of 24 inputs must be observed. |
| `POST /api/assessments/brain` | Yes | Yes | `multipart/form-data`, image field `mri_image` (compatible alias: `image`). PNG, JPEG, or BMP; at most 7 MiB; dimensions at least 32×32 and at most 25 million pixels. |

Successful submissions return `201` with a persisted `assessment`. Tabular results include model ID/version, raw model score, frozen operating threshold, `calibrated: false`, local SHAP contributions, input summary/completeness, limitations, and next steps. Diabetes is labeled **Diabetes & Prediabetes Screening**. Kidney output is a screening classification and does not stage CKD.

Brain output includes the predicted class, all four raw softmax scores, dimensions, Grad-CAM status, segmentation status/threshold when run, limitations, and private asset references. Class indices are fixed: `0 glioma`, `1 meningioma`, `2 no_tumor`, `3 pituitary`. Segmentation runs only for a predicted tumor class; an empty/no-tumor segmentation result is not validated. Grad-CAM is a coarse view of regions influencing classification, not a tumor boundary.

Success response shape:

```json
{
  "status": "success",
  "assessment": {
    "id": "server-generated-id",
    "module": "cardiovascular",
    "created_at": "ISO-8601",
    "model": {"id": "cardiovascular_catboost", "version": "verified-run-id"},
    "inputs": {},
    "result": {"classification": "screen_positive", "model_score": 0.0, "decision_threshold": 0.0, "calibrated": false},
    "explanation": {"method": "CatBoost SHAP", "output_scale": "raw_margin_for_positive_class", "features": []},
    "limitations": [],
    "status": "complete",
    "assets": []
  }
}
```

The example above is illustrative, not a prediction. SHAP values are signed raw-margin contributions and are not causal medical findings. Scores are not clinical diagnoses or calibrated risk probabilities.

## Assessment History, Assets, and Reports

| Method and path | Auth | CSRF | Response |
|---|---|---|---|
| `GET /api/assessments?module=&page=1&per_page=20` | Yes | No | User-owned paginated records. `module` accepts `cardiovascular`, `diabetes`, `kidney`, `brain`; `heart` is an alias. `per_page` is capped at 100. |
| `GET /api/assessments/<assessment_id>` | Yes | No | One user-owned stored result, or 404. |
| `DELETE /api/assessments/<assessment_id>` | Yes | Yes | Delete one owned assessment and its private assets, or 404. |
| `GET /api/assessments/<assessment_id>/assets/<asset_type>` | Yes | No | Private image bytes for an owned assessment. Supported types: `original`, `gradcam`, `gradcam_overlay`, `mask`, `segmentation_overlay`. Uses private/no-store caching. |
| `GET /api/assessments/<assessment_id>/report` | Yes | No | PDF generated from the stored result and model version; includes available authorized brain assets. |

Assessment and asset ownership is checked against the authenticated session. Non-owned or missing IDs return 404 to avoid confirming another user's record. The brain assets use server-generated names under the private instance directory and are not served from the public static directory.

## Medical Assistant

| Method and path | Auth | CSRF | Request and response |
|---|---|---|---|
| `GET /api/assistant/csrf-token` | No | No | Returns `{csrf_token}` for same-origin session clients. |
| `POST /api/assistant/chat` | Yes | Yes | JSON `{message, use_patient_context?}`; the authenticated identity comes only from the session. Returns the validated Phase 07 structured assistant response. |

The assistant can return an in-band `service_unavailable` response with HTTP 503, or 429 for provider rate limiting. Its evidence tools use fixed MedlinePlus and DailyMed hosts. Medication lookup may return `ambiguous` instead of choosing a label. The assistant is educational, does not prescribe, and must not treat a screening result as a diagnosis.

## System Status

| Method and path | Auth | Behavior |
|---|---|---|
| `GET /api/health` | No | Lightweight Flask availability check: `{status: "ok"}`. |
| `GET /api/ready` | No | Reports Flask, SQLite, each selected model state (`ready`, `not_loaded`, `missing`, `dependency_unavailable`, or `failed`), and assistant configuration status. Returns 503 while degraded. Does not load models or call Groq. A key alone is `configured_unverified`, not proof of live assistant availability. |

## Error Contract

New JSON API validation/auth/ownership/model errors use:

```json
{"error": {"code": "validation_error", "message": "A safe, user-facing explanation."}}
```

Common HTTP statuses are 400 (invalid request, validation, or CSRF), 401 (unauthenticated), 404 (missing or not owned), 413 (request too large), 415 (unsupported upload), 429 (assistant provider rate limit), 503 (model or optional external service unavailable), and 500 for unexpected operation failure. Responses never expose stack traces, credentials, or internal filesystem paths. Assistant provider unavailability is returned using the assistant's structured response schema.
