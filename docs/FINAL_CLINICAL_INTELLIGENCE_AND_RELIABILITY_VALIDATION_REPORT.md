# MDDS 2.0 final clinical intelligence and reliability validation

The tested branch is `feature/brain-reliability-medical-assistant`, starting from `57ce0e71d506344fcfc1a82d2319c5c595d7393e`. The browser, MRI replay and automated suites establish engineering behavior for the cases below. Provider availability and the breadth of medication evidence remain limits. The observed defects required code changes, listed with the reproduction evidence and implementation rationale in the [root cause and recovery report](MDDS_FINAL_ROOT_CAUSE_AND_RECOVERY_REPORT.md).

## Assistant and saved context

| Check | Evidence |
| --- | --- |
| Eight symptom reports | Authenticated browser posted illness, headache, fever, persistent cough, stomach pain, dizziness, high blood pressure and weakness. Each returned one focused question without invoking a tool or falling back to the introduction. |
| Emergency handling | The same browser verified severe chest pain, difficulty breathing, stroke symptoms, loss of consciousness and severe allergic reaction. Standard E2E verified the mixed statement “I have no chest pain and cannot breathe” and its emergency alert. |
| Conversation behavior | “Since yesterday” used the immediately preceding symptom question when consent was on. A Python script request returned the scope refusal. |
| Records and consent | Standard E2E exercised saved retrieval across all four assessments, new chat, follow-up, one simulated request interruption and retry with a single user message, and persisted revocation after sign-out and sign-in. An authenticated replay with two saved MRI results verified latest, follow-up, comparison, revoke and restore. Owner isolation was verified in backend tests. |
| Live Groq education | The configured `openai/gpt-oss-120b` provider produced an HTTP 200 hypertension answer. The browser matched the JSON reply and displayed both retrieved MedlinePlus source links. |

## Medication evidence

The initial live Metformin request reached retrieval but received HTTP 429 on a final provider call. Later attempts returned 503 for Metformin and 429 for a side-effects question. The test sequence stopped on rate limiting. A live Ibuprofen response exposed two evidence defects. It used a broad topic as a product label and later claimed strengths absent from the cited source.

The server now verifies DailyMed product metadata against its exact citation, rejects search listings as clinical evidence, and routes simple Metformin and Ibuprofen definition questions to the corresponding MedlinePlus purpose section. In the final authenticated run **both definition questions returned HTTP 200 from live Groq**. Chromium verified the API summary, rendered each exact drug monograph link, and showed no strength or product label in either answer.

| Lookup | Observed result |
| --- | --- |
| Exact active ingredient and generic name | MedlinePlus drug articles for Metformin and Ibuprofen both returned HTTP 200. General education can use those drug articles without selecting a marketed presentation. [Metformin](https://medlineplus.gov/druginfo/meds/a696005.html) and [Ibuprofen](https://medlineplus.gov/druginfo/meds/a682159.html). |
| Brand, formulation and strength | The current DailyMed generic lookup returned no result for the brand Glucophage. Generic Metformin and Ibuprofen produced multiple candidates. Adding 500 mg tablet or XR 500 mg for metformin hydrochloride, or 200 mg tablet for ibuprofen, still left insufficient listing detail to select a product. No product was chosen. |
| Independent label check | An explicitly identified DailyMed set returned HTTP 200 as structured product labeling. It describes film-coated metformin hydrochloride tablets in 500, 850 and 1,000 mg strengths. It includes a boxed warning for lactic acidosis and contraindications covering severe renal impairment, hypersensitivity and metabolic acidosis. This was an engineering source check for that specific label. [DailyMed product label](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=fc466c46-abaa-4675-aef2-4b1a1adfd912). |
| Evidence coverage | MedlinePlus health-topic search returned no exact evidence for the combined interaction query or for Metformin side effects and missed dose. The official drug articles can be consulted separately. Patient-specific interactions, missed-dose and kidney-risk answers remain unverified end to end. |

## MRI and the four assessment models

- Replayed the exact saved Meningioma image locally. All four saved scores matched and the masks were pixel-identical. The explicit classifier abstention explanation now appears in the authenticated viewer. The original record was read-only. See the replay and threshold details in the [root cause and recovery report](MDDS_FINAL_ROOT_CAUSE_AND_RECOVERY_REPORT.md).
- Regression tests covered Glioma, Meningioma, Pituitary Tumor, No Tumor, valid highlighted regions, empty and missing masks, disagreement, invalid images, a missing checkpoint and incorrect checkpoint class order. The standard browser disagreement screenshot uses a synthetic structured response. Actual inference used the stored image separately and a real BRISC sample in the standard suite.
- All five selected checkpoint SHA-256 hashes matched. Cardiovascular, Diabetes, Kidney and Brain MRI completed in the real-API browser workflow. Existing tests covered invalid values and validated schema requirements, including Diabetes 13 required and Kidney 24 fields with at least 22 observed. All four downloaded PDFs were opened, text checked and visually inspected. Each had a finding, meaning and next step. No raw model score field was displayed.

## Screenshots and test evidence

- [Symptom follow-up](screenshots/final-clinical-validation/assistant-symptom-follow-up.png)
- [Emergency alert](screenshots/final-clinical-validation/assistant-urgent-guidance.png)
- [Live Groq citations](screenshots/final-clinical-validation/live-education.png)
- [Live Ibuprofen drug monograph](screenshots/final-clinical-validation/live-ibuprofen-monograph.png)
- [Live Metformin drug monograph](screenshots/final-clinical-validation/live-metformin-monograph.png)
- [Disagreement UI fixture](screenshots/final-clinical-validation/mri-disagreement-ui-fixture.png)
- The exact case viewer screenshot and rendered PDF review grid remain local under the ignored `frontend/test-results/` directory. The original private assessment and image were excluded from Git.

| Suite | Result |
| --- | ---: |
| Backend pytest | 217 passed |
| Focused assistant, evidence and safety | 107 passed |
| Focused MRI and reports | 36 passed |
| Frontend Vitest | 61 passed |
| Production Vite build | Passed |
| Standard real-API Chromium Playwright | 3 passed |

## Limits

The historical headache screenshot could not be tied to a stored historical turn. The same input now takes the deterministic symptom path in the browser. The application is an engineering screening workflow, with no new independent clinical validation, guaranteed triage coverage or external MRI calibration demonstrated here.

## Git delivery

- Assistant evidence, safety, browser regression and unit tests are in `917b18a819246ee388e376562a4ea7e8d1be2520`.
- MRI interpretation and its regression test are in `ee57fee4e76c80b45bf4e7f8826be607c4081abe`.
- The validation reports and selected evidence are in the following report commit on `feature/brain-reliability-medical-assistant`. Git identifies that commit by the revision containing this report.
