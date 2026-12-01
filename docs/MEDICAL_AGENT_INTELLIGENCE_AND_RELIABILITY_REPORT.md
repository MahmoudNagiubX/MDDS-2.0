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
