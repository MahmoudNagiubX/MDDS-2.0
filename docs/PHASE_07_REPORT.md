# Phase 07: Agentic Medical Assistant

## Status

**PASS WITH LIMITATIONS.** The bounded assistant, evidence tools, response validation, safety checks, authenticated routes, and regression tests are implemented. MedlinePlus and the DailyMed search path were exercised live. A live Groq request could not be made because `GROQ_API_KEY` was not configured, so end-to-end model tool selection and response generation remain unverified against the authenticated account.

## Implementation

The existing Flask chatbot route now calls one `MedicalAgent` service. The service screens messages first, optionally loads patient-owned context after explicit per-turn consent, runs an allowlisted local tool loop, asks the model for a structured final response, validates it with Pydantic, and resolves citation IDs only against source metadata returned by tools. Tool calling and the final JSON response are separate provider requests. The loop is bounded to four tool-call rounds and four executions, with duplicate-call detection, input/result limits, provider timeouts, and safe fallback responses.

The default configurable Groq model is `openai/gpt-oss-20b`. Groq's current model page lists it, and its documentation describes local tool execution and the limitation that Structured Outputs cannot be combined with tool use in one request. The implementation therefore separates those stages and uses JSON mode, Pydantic validation, and one bounded correction attempt. Model listing is not proof that this account can invoke it; account access was not tested without a key. [Groq models](https://console.groq.com/docs/models), [local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling), [structured outputs](https://console.groq.com/docs/structured-outputs)

### Tools

| Tool | Source and behavior | Verification | Limitations |
|---|---|---|---|
| `search_medical_knowledge` | Fixed MedlinePlus XML web-service endpoint; returns bounded topics, summaries, source URLs, and retrieval time | Live generic query returned 3 results from MedlinePlus; failure and malformed XML paths are mocked in tests | Generic search only; result summaries are not a diagnosis. The service documentation requests attribution and recommends caching; results are cached for 24 hours. [MedlinePlus Web Service](https://medlineplus.gov/about/developers/webservices/) |
| `lookup_medication` | Fixed DailyMed REST v2 search and product-label endpoints; extracts product-specific labeled uses, contraindications/warnings, and verified prescription status | Live `metformin 500 mg tablet` search returned `ambiguous`; no product was selected or synthesized. The ambiguity path is intentionally safe. | Exact strength/form did not identify one sufficiently specific label in the live query. DailyMed is US labeling and is not an interaction checker or evidence of Egyptian brand availability. [DailyMed Web Services](https://www.dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm) |
| `get_patient_context` | Read-only, allowlisted fields from the current database for the server-authenticated user; only offered when `use_patient_context` is true | Authorization, consent flag, and missing-field behavior covered with synthetic database tests | The current profile schema has no health-profile fields, so this currently reports context unavailable rather than inventing values. |
| `get_assessment_results` | Read-only prediction history query restricted in SQL to the authenticated user's ID | User scoping and API identity handling covered by tests | Reports legacy recorded results only. It does not run the five Phase 04–06 models or infer diagnoses. |

MedlinePlus provides ranked topic search results in XML, and its published use policy recommends caching and a request limit; the implementation uses a fixed endpoint, bounded requests, one retry, and a 24-hour in-memory cache. [MedlinePlus service and use policy](https://medlineplus.gov/about/developers/webservices/)

## Response and safety behavior

The JSON contract includes `status`, `response_type`, `urgency`, `summary`, clarification questions, key points, medication information, next steps, warning signs, verified sources, limitations, and tools used. Request fields are strict; extra fields such as a client-supplied user ID are rejected. Model-generated source URLs are not accepted: the model can cite only IDs that map to evidence retrieved in that turn.

Safety checks prioritize urgent symptom guidance before evidence searches, distinguish common negation and historical-symptom phrasing, refuse autonomous prescription and prescription-dose change requests, ask for missing safety context before individualized OTC discussion, and explain that screening scores are not diagnoses. A response validator also rejects generated personal medication or dosing instructions. These English-language heuristics and validators are software safeguards, not a clinically validated triage system; they can miss or misclassify phrasing and must not be used to rule out emergencies.

Patient context is off by default and requires explicit per-turn opt-in. The application resolves identity from the Flask session and never accepts a user-selected patient ID. Common direct identifiers are redacted from message text before provider transmission and chat-history storage; this is not complete de-identification. When context use is enabled, relevant allowlisted health and assessment information may be sent to Groq. No real patient record was used for tests or live requests. Tool results are not stored as conversation history.

## API

- `GET /api/assistant/csrf-token` returns a CSRF token for same-origin clients.
- `POST /api/assistant/chat` requires an authenticated Flask session, JSON, and the existing CSRF protection. Request: `{"message":"...", "use_patient_context": false}`. Response uses the validated schema above.
- Status handling: `200` for a validated response, `400` for invalid fields, `401` for missing/inactive session, `415` for a non-JSON request, `429` for an upstream rate-limit response, and `503` when the assistant/provider is unavailable.
- The existing `/chatbot` page uses the same service and keeps the context checkbox unchecked by default.

## Verification

### Automated tests

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest -q -rs` | **89 passed, 4 skipped** in 30.20s. The backend environment intentionally lacks PyTorch and CatBoost; those four model/training smoke modules skip there. |
| `.\.venv-training\Scripts\python.exe -m pytest tests\test_brain_data_loaders.py tests\test_brain_training_datasets.py tests\test_gradcam_smoke.py tests\test_tabular_model_serialization.py -q` | **8 passed** in 17.09s. |
| `.\.venv\Scripts\python.exe -m pip check` | No broken requirements. |
| `.\.venv-training\Scripts\python.exe -m pip check` | No broken requirements. |
| `.\.venv\Scripts\python.exe -m compileall -q app model_training` | Passed. |

Tests mock Groq and provider failures; no automated test sends data to an external LLM. The API tests cover authentication, request validation, user identity, CSRF, missing Groq configuration, provider failure, and rendering of structured sources. Live generic retrieval is reported separately above.

### Groq and live smoke tests

The environment did not have `GROQ_API_KEY` set and no local `.env` file was present. Therefore there was no authenticated Groq model availability check and no live end-to-end assistant answer. Groq's public model documentation currently lists `openai/gpt-oss-20b`; the actual account's permissions, quota, and successful tool-call behavior remain unverified. [Groq supported models](https://console.groq.com/docs/models)

The live MedlinePlus request used only the generic query "high blood pressure." The live DailyMed request used only the generic medication query "metformin 500 mg tablet" and returned ambiguity; no medication advice was generated from it. No patient data was sent.

## Frozen model integrity

All five artifacts exist locally and their SHA-256 values match `configs/model_selection_manifest.json`. No model files, thresholds, or manifest entries were changed in Phase 07.

| Model | Size (bytes) | SHA-256 |
|---|---:|---|
| Cardiovascular CatBoost | 1,243,496 | `7c0c0281c4dc84a5614778b4cc36d0d681ed3e96ddb474336968f8e283d8e336` |
| Diabetes CatBoost | 560,952 | `0dcdaa3ea7fcdf6939a3a11f08c663304454016bc108e1ca20d4b779dc36e577` |
| Kidney CatBoost | 14,540 | `7383062a13beb2149fea92241a8e2d7c38ab19501d4c653a205abeeadace890d` |
| EfficientNet-B2 | 31,283,283 | `5cd851bac9cbc14d81b45827ca4c6f8b856e24a253d5847040461a6fd38f6bc7` |
| U-Net / ResNet34 | 97,921,467 | `f61f86be67a6779b909626f222dfa4e25ce69efd1444de1e521a89ad24567262` |

## Limitations and Phase 08 handoff

- Configure a private Groq key and verify the selected model with the project account before enabling live assistant use.
- Product-specific DailyMed lookups can remain ambiguous; the assistant must ask for clarification or present the search source without combining product labels.
- Current user profiles contain no health-context fields. Phase 08 must define patient-profile schema, consent, and retention rules before adding those fields.
- Phase 04-06 artifacts remain frozen and are not integrated into new prediction APIs. Phase 08 can connect the assistant to existing user-owned results through the read-only interface and integrate model inference separately.
- Identifier redaction is pattern-based and not a guarantee of de-identification. Avoid entering identifying information.
- This academic prototype is not a clinician, diagnosis, validated triage system, calibrated clinical risk estimate, or autonomous prescribing service.

The session-authenticated API, CSRF route, structured response, verified-source contract, user-scoped history interface, and existing session model are ready for React and patient-workspace integration in Phase 08. No Phase 08 implementation was started.
