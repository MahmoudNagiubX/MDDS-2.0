# Medical Agent Intelligence and Reliability

Branch: feature/brain-reliability-medical-assistant
Baseline: b6a43887923bdfe5d051a4d5bb013a3b6129560f

## Findings and changes

- The profile already stores assistant consent. Chat required a second opt-in. The JSON API now uses the saved consent gate when the old request flag is omitted. Explicit opt-out is still honored, and the existing workspace service checks ownership and consent. No database migration is required.
- A conversation's pinned assessment could override a request for a newer or different result. The agent now resolves those requests separately and can compare the two latest records of a requested type or find an earlier result relative to a pinned record. The assistant uses saved patient interpretations and does not attach MRI images to the provider request.
- Validation failures were collapsed into a generic error. The API now distinguishes an invalid message, assessment reference, or conversation history. The original screenshot interaction has not been reproduced.
- Example: “Compare my last two MRI results” now returns the dates and stored findings for both records. An inconclusive record stays inconclusive, even if the underlying classification score is high.

## Verification and open items

- A new backend regression test covers MRI comparison with a pinned older record.
- Live Groq generation has not been verified.
- Browser evidence and the full consent and retrieval acceptance flow require the frontend changes and real-API verification.

## Recorded test runs

- Full backend suite: 165 passed after the assessment routing change.
- Focused assistant suite: 21 passed after adding the medical scope regression.
- Live Groq smoke test: the configured provider was contacted with a generic hypertension question. Both generated answers failed the citation requirement, and the run registered no evidence tools. No grounded live answer was verified.
- Frontend, Playwright, screenshots, and the exact quick-topic failure are still outstanding.

Backend implementation commits: 51965e45edc5069754fcf51df299d48088d57a40 and 88961eebbf23ebe787ef1aa84a7bf664b60b2de4.

## Final integration pass checkpoint

- Passed: 167 backend tests, including 22 focused assistant tests. A new test checks that a direct definition has evidence when the provider makes no tool call.
- Passed: live Groq answered “What is hypertension?” after the server retrieved MedlinePlus evidence. The validated response cited https://medlineplus.gov/highbloodpressure.html. This was an agent smoke test, outside the browser.
- Passed on the delegated frontend draft: 53 frontend tests and production build. The JavaScript project has no TypeScript check script.
- Failed: Playwright main authenticated flow stopped at an assertion that excludes any Model score text. Two other Playwright scenarios passed. The new consent and MRI memory acceptance flows, retry verification in the browser, and screenshot delivery remain open.
- Hydrogen XHigh was still active at the last check. Its frontend edits remain local and uncommitted pending browser verification.
- Backend commit: c87917730aeb7c72216ae5e482b2c2f12427d2a1.

## Browser acceptance update

- Hydrogen XHigh finished the frontend implementation. Independent verification passed 53 frontend tests and the production build.
- The first real MRI chat on a fresh server exposed lazy tool initialization after the saved-record path. Moving initialization before that path allows saved-result explanations to work independently of Groq. Context-aware reassurance and segmentation wording now pass the scope guard.
- Passed: all 3 Playwright scenarios. The authenticated scenario verifies exact record IDs for new-chat MRI, three MRI follow-ups, another new MRI chat, and separate Heart, Diabetes, and Kidney explanations. Revoking consent in Profile & Settings changed the header to Context: Off and the API returned no assessment reference or retrieval tools.
- Passed with limitations: the quick-topic request reached the API and displayed the expected provider-unavailable response in the isolated browser server. The historic invalid-request trigger was not reproduced. Retry is covered by frontend tests. A browser retry capture, post-login consent recheck, and rendering a live Groq answer in the browser were not verified.
- MRI follow-ups reuse the canonical saved interpretation and next steps. The fixture had a classification finding plus a highlighted region. This run did not exercise a disagreement fixture in the browser.
- Inspected screenshots: [initial / Context On](screenshots/medical-agent-final-completion/assistant-initial-no-steps.png), [MRI in a new chat](screenshots/medical-agent-final-completion/assistant-mri-new-chat.png), [follow-up](screenshots/medical-agent-final-completion/assistant-mri-follow-up.png), [Heart explanation](screenshots/medical-agent-final-completion/assistant-heart-context.png), and [Context Off after revocation](screenshots/medical-agent-final-completion/assistant-context-off.png).
- Integration commits before this report: c879177, 1cd9ae7, and ab04e3d. The final delivery commit is the revision containing this section.

## Patient-facing refinement and white scrollbars

- The assistant recognizes plural result requests. “What changed” compares the selected record with the next earlier record of that assessment type. An inconclusive MRI preserves the leading classifier category and distinguishes an empty segmentation from an unavailable segmentation.
- Hydrogen XHigh returned HTTP 429 with an individual quota reset estimate of approximately 1 hour 42 minutes. It produced no edits. The project lead then authorized Codex to complete this frontend and PDF pass directly.
- The shared result presentation omits raw scores across all four models. The MRI viewer and PDFs display a leading classifier pattern for saved disagreement records when a recognized category is available. Conclusions remain explicitly inconclusive. The report uses one next-step heading and retains the saved finding, recorded details and relevant limitations.
- Shared scrollbar thumbs are white in both themes. Chromium checked the white token, 10px scrollbar rule and distinct light and dark tracks.
- Passed: 168 backend tests, 53 frontend tests, Vite production build, and 3 Chromium Playwright scenarios with real Flask APIs and inference. The browser clicked the exact MRI starter, verified the saved ID and follow-ups, simulated one failed connection and verified retry kept the assessment ID and a single user message. It also verified retrieval for Heart, Diabetes and Kidney, consent revocation, and Context Off after signing in again.
- Live Groq answered “What is hypertension?” and returned validated MedlinePlus citations for High Blood Pressure and How to Prevent High Blood Pressure. The live smoke test ran outside the browser.
- All four browser-downloaded PDFs were rendered and inspected. Each was one page with a saved record identifier, finding and next action. Raw scores were absent. MRI report images and the viewer capture are kept in local Playwright output.
- Browser evidence: [result pages and assistant](screenshots/medical-results-refinement/).
- Limitations: comparing two MRI records was covered by the backend suite. The real browser used one saved MRI with a highlighted region and an unsupported colorful PNG. The image guard does not establish anatomical validity or detect all out-of-domain scans. No patient-level confidence or new calibration validation was established. Saved interpretations are in English. The historical failing environment was not reproduced.
- Dataset label reference: [BRISC dataset publication](https://www.nature.com/articles/s41597-026-06753-y).
- Implementation commits: 532f32d and 149c761 on feature/brain-reliability-medical-assistant.
