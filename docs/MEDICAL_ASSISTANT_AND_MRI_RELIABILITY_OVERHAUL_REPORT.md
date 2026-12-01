# Medical Assistant and Brain MRI reliability overhaul

Branch `feature/brain-reliability-medical-assistant` started at `1dc4eb051caafcf4c6048205a747cf5116394f30`. The design comparison was written before implementation. [Research and architecture decision](MEDICAL_ASSISTANT_AND_MRI_RELIABILITY_RESEARCH.md).

## Root causes and reproduction

- The scope allowlist rejected “i feel too ill” and “since yesterday” before provider initialization. “i have a headache” passed the baseline allowlist, so the second reported generic reply could not be reproduced on this checkout. The frontend sent only assistant summaries in consented history, which omitted the specific question that a short reply answered.
- MRI commit `57095e8` changed result interpretation to require a verified mask pixel count. Running its parent implementation on an identical structured Meningioma result with segmentation marked available and no count returned `screening_finding`. The current implementation returned `uncertain`. With a count of 320 both returned a finding, and with an empty mask both returned disagreement. This reproduces the reported display mechanism, independently of both inference models.
- The exact screenshot upload and its prior assessment were not identified from the supplied context. A same-image comparison of logits, probabilities, preprocessing and mask area for that specific case remains unverified.

## Implementation

- `medical_safety.py`, `symptom_intake.py`, `medical_agent.py`, `prompts.py`, and `AssistantPage.jsx` implement early red-flag handling, brief symptom intake, bounded follow-ups with the actual preceding question, clearer unknown-intent handling, and a check against generated generic introductions. English and Arabic are covered for common deterministic intake and emergency phrases. In-chat continuity continues to depend on saved consent.
- Known single-ingredient medication questions use a bounded DailyMed lookup if the provider skips retrieval and no evidence was found. Exact label disambiguation, source validation, and safeguards against personalized medication instructions use the existing tool and response pipeline.
- `patient_interpretation.py`, `patientInterpretation.js`, `BrainPages.jsx`, `AssessmentPages.jsx`, and `report_service.py` distinguish supporting segmentation, confirmed disagreement between automated checks, and missing or invalid region data. The displayed subtype comes from the saved classifier category. A mask is treated as region evidence only.
- All five selected checkpoint SHA-256 digests matched the manifest. The runtime checked the classifier ordering during real inference. The order is 0 glioma, 1 meningioma, 2 no tumor, 3 pituitary. Git comparison against the interpretation change showed no changes to the MRI service, manifest or dataset preprocessing files. This pass changed zero model artifacts, thresholds or preprocessing transforms.

## Verification

- Backend pytest **199 passed**. The final scope adjustment was also checked with **58 passing focused assistant and safety tests**. Coverage included medication retrieval when the provider skips tools, common symptom phrases, emergency routing, incomplete and invalid masks, incorrect checkpoint mapping, and a missing checkpoint.
- Frontend Vitest **61 passed** and Vite production build **passed**.
- Authenticated Chromium against isolated Flask and actual model artifacts **3 passed**. Coverage included the three-turn symptom flow, all four assessments, report downloads and MRI visual layers, saved MRI and other assessment replies, new chats, assessment continuity, injected request failure and retry, consent revocation, and unsupported image rejection. The displayed MRI disagreement was exercised with an intercepted structured fixture.
- Live service checks retrieved three MedlinePlus sources for hypertension. DailyMed returned an ambiguous metformin label search with one source, so no exact product was selected. Both live Groq answer attempts reached retrieval and then returned a provider rate limit. Successful live generation and browser rendering of a generated medication explanation remain unverified.
- Inspected [authenticated symptom follow-up](screenshots/assistant-mri-reliability/assistant-symptom-follow-up.png) and [MRI disagreement UI fixture](screenshots/assistant-mri-reliability/mri-disagreement-ui-fixture.png).

## Limits

The deterministic intake covers common expressions and a short follow-up sequence. Free-form bilingual dialogue and medication answers still rely on the provider. Product-label retrieval cannot establish that two medications are safe to combine. The MRI domain guard is not independently validated for all scanners and anatomical slices. No new patient-level performance or calibration claims are made.

## Delivery

- Assistant implementation `fc1c5d60a05af9fd6127272734eea1befeafb092`.
- MRI and integration implementation `757bc87053bed05d3107d2705b591fbfc2ec047b`.
- The branch tip is the commit containing this report and the two inspected screenshots.
