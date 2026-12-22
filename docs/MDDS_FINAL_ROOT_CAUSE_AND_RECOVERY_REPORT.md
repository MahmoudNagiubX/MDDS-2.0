# MDDS 2.0 root cause and recovery

## What the evidence established

**Assistant.** The current React composer sends the exact message to `POST /api/assistant/chat`. The Flask route validates it and passes the authenticated user and consent request to `MedicalAgent.respond`. The safety check runs first, then deterministic symptom intake, scope and saved assessments, then bounded provider and tool execution when needed. The previous allowlist explains the reproduced “I feel too ill” failure. The exact headache message already matched that allowlist, and the local persisted chat logs had no matching historical turn that could tie the screenshot to a specific deployment or response path. The current authenticated browser sent “I have a headache” and “I have a fever” to the API and displayed a focused duration question for each. No provider or evidence tool ran on either turn.

Two actual emergency-routing defects were reproduced. Short symptom statements were treated as missing present-tense context. A preceding denial also suppressed “and cannot breathe” despite the second clause stating an emergency symptom. Seven new regression cases distinguished these short reports from educational, negated and historical wording. Six cases failed on the baseline and passed after the targeted fix.

**Exact saved MRI.** Using the supplied ID, the configured local SQLite database was opened read-only and the stored original PNG and mask were located through their private asset rows. The Meningioma classification was below the configured accept threshold and the segmentation was available. This is classifier abstention with a visible region. The earlier missing pixel-count regression is a separate case.

| Replay check | Result |
| --- | --- |
| Stored image and decoding | Original stored PNG, 250 × 269, RGB. SHA-256 recorded locally for the PNG, decoded RGB bytes, and both inputs. |
| Classifier preprocessing and output | Bilinear RGB resize to 260 × 260 with ImageNet normalization. EfficientNet-B2 output shape 1 × 4. Runtime label order is glioma, meningioma, no tumor, pituitary. Logits rounded to 6 decimals were 0.069809, 5.983344, −11.510572, −0.678525. |
| Scores | Temperature-scaled scores were 0.040424, 0.932315, 0.000087, 0.027174, in runtime class order. Maximum absolute difference between stored and replayed scores was **0.0** on this machine. These are engineering values, not clinical probabilities. |
| Segmentation | U-Net/ResNet34 received 256 × 256 RGB with the same normalization. Sigmoid values were thresholded at 0.30. Nearest-neighbor resizing restored the 250 × 269 mask. The exact same 1,187 pixels were highlighted in both masks. |
| Decision | The 0.932315 Meningioma score was below the configured 0.993997 selective acceptance threshold. The stored and replayed states both remained `abstain_uncertain` with `below_validated_selective_threshold`. |
| Display | The result remains “Inconclusive MRI Result” with “Classifier Result: Meningioma.” The new explanation distinguishes the highlighted region from classifier uncertainty without revealing scores to the patient. |

The manifest and all five selected checkpoint hashes matched. This replay did not modify or re-save the source assessment, change preprocessing, alter thresholds, or retrain models. Private source images, original record identifier and hashes stay local.

## Research and selected approaches

| Problem and approach | Complexity, failure mode and test |
| --- | --- |
| Route time-sensitive messages before retrieval or generation. Keep short symptom follow-up on recently consented turns. | Low. Pattern coverage is bounded and educational wording can resemble a symptom report. Test positive, negated and historical examples, then verify the actual API and browser. [MedlinePlus emergency guidance](https://medlineplus.gov/ency/article/001927.htm). |
| Keep general medical questions and medication evidence on the existing bounded tool loop with typed output and source checking. | Low to moderate. Groq can rate-limit between tool calls and final generation. A search hit can identify a product without providing its label content. Test literal retrieved sources and reject clinical answers whose only evidence is a search index. [Groq local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling) and [Groq rate limits](https://console.groq.com/docs/rate-limits). |
| Distinguish MedlinePlus topic search, drug articles and DailyMed product labels. Keep ambiguity explicit. | Low for conservative validation. Product results may omit strength or formulation in listing titles, and a verified product still cannot establish individual treatment suitability. Verify actual source URLs, match metadata and warnings. Avoid an arbitrary product selection on a generic query. [MedlinePlus web service](https://medlineplus.gov/about/developers/webservices/) and [DailyMed web service](https://www.dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm). |
| Keep saved assessment routing deterministic with server-side consent and ownership checks. Use client history for follow-up context within the existing limits. | Low. Stale references or revoked consent can lead to incorrect reuse. Compare two records, validate record ownership, and revoke and restore consent. |
| Preserve calibration, mask processing and selective abstention. Explain the persisted reason across the result API and consumers. | Low. A valid mask does not validate the classifier's leading subtype, and in-domain calibration can fail on new image domains. Replay the original and exercise opposing synthetic states. [Temperature scaling study](https://proceedings.mlr.press/v70/guo17a.html) and [IMDRF good machine learning practice](https://www.imdrf.org/documents/good-machine-learning-practice-medical-device-development-guiding-principles). |

## Changes

- `app/services/chatbot/medical_safety.py` handles complete shorthand emergency statements and independently asserted inability to breathe. Explicit education, negation and history remain covered by regression tests.
- `app/services/chatbot/medical_agent.py` rejects a DailyMed results index as the sole evidence for a factual reply and rejects medication entries sourced only to search pages. Clarifying responses can still cite the list of candidate labels.
- The live ibuprofen reply exposed a second issue. A broad MedlinePlus article titled “Pain Relievers” was rendered as the product label because the structured response accepted provider-written label metadata. `response_schema.py` now requires the medication entry to cite the matching DailyMed Set ID and URL, uses the server-retrieved title, and omits unverified revision dates. `prompts.py` explains the distinction, and `tests/test_medical_response_schema.py` verifies both rejection and acceptance.
- A subsequent live reply omitted the false label but still gave an unsupported strength claim. For basic definitions of the two tested drugs, `medical_tools.py` now retrieves the purpose section from the exact MedlinePlus drug monograph and `medical_agent.py` sends that evidence directly to structured generation. It rejects strength claims and generated label cards on this path. `tests/test_medical_tools.py` and `tests/test_medical_agent.py` verify the source and retry validation. `AssistantPage.jsx` labels the retrieval in the browser.
- `app/services/patient_interpretation.py` explains below-threshold abstention and, separately, whether a region was highlighted.
- `tests/test_medical_safety.py`, `tests/test_medical_agent.py`, `tests/test_patient_interpretation.py`, and `frontend/e2e/phase09.spec.js` cover the reproduced defects and the real browser emergency alert.

## Verification and remaining limits

See the [final validation report](FINAL_CLINICAL_INTELLIGENCE_AND_RELIABILITY_VALIDATION_REPORT.md) for test counts, provider availability, the medication source audit and inspected screenshots.

All four PDF downloads were rendered and inspected. Each was one page and included a finding, meaning and next step. No “Model score” field was present. The standard suite used a real BRISC glioma upload and a clearly separated synthetic disagreement fixture. In a separate authenticated local browser, the original stored Meningioma image was uploaded twice to a temporary test account. Both API responses agreed with the viewer's inconclusive summary and classifier label. Latest lookup and follow-up selected the expected saved test record, comparison returned two saved results, and retrieval stopped on consent revocation and resumed after restoration. The private screenshot is kept in the ignored local Playwright output.

The historical headache screenshot cannot independently identify the exact failed branch or provider reply. The current path and related prior guard failure are reproducible. The MRI checks are an engineering gate for the available image domain, with no claim of independent patient-level clinical validation.

## Before and after evidence

The original user-reported headache screenshot is historical evidence without a matching saved chat row. The inspected browser response prior to the medication fix showed a general topic as a product label. That exploratory capture is local at `frontend/test-results/private-mri-replay/ibuprofen-live.png`. The verified after capture shows the exact [Ibuprofen drug monograph](screenshots/final-clinical-validation/live-ibuprofen-monograph.png). The saved MRI’s original classifier decision is reproduced in the table above, and the inspected after screenshot of the exact case is local at `frontend/test-results/private-mri-replay/exact-case-summary.png`.

The verified implementation tip is `ee57fee4e76c80b45bf4e7f8826be607c4081abe` on `feature/brain-reliability-medical-assistant`. See the final validation report for the two implementation commits and the evidence commit.
