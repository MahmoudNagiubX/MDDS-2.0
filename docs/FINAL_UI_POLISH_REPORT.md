# MDDS 2.0 — Final UI Polish

## Changes

- Enlarged the Assistant's AI Doctor illustration to a 184px desktop stage and 124px mobile stage. The conversation avatar remains compact.
- Removed the persistent Shared Context side panel and the header readiness pill. The Context button still opens consent controls and Privacy settings; the composer opt-in and API payload are unchanged.
- Added a non-blocking four-step Assistant rail that follows question and response progress. All four suggested prompts and the chat composer remain available.
- Removed the Kidney `N of 24 supplied · min 12` chip. The minimum of 12 supplied features remains enforced before submission.
- Increased shared assessment step counter, label, index, and active section heading sizes slightly.
- Added global theme-aware scrollbars using MDDS palette tokens, rounded WebKit tracks/thumbs, hover colors, and Firefox `scrollbar-width`/`scrollbar-color` fallback.

## Verification

- `npm.cmd test -- --reporter=dot`: passed, 8 files / 44 tests.
- `npm.cmd run build`: passed, Vite transformed 2,704 modules.
- `npm.cmd run test:e2e`: passed, 3/3 tests against the Flask test server, including real assessment, report, MRI, history, and Assistant routes.
- Targeted Playwright integration rerun after adding visual evidence and scrollbar assertions: passed, 1/1. It checked the Kidney chip, Assistant layout and context dialog, and Chromium light/dark scrollbar token changes.
- Reviewed Chromium screenshots at 1440×960 and 390×844. The Assistant doctor stage measured 184px on desktop; the mobile Assistant remained within the viewport. Kidney showed the larger step labels with no count chip.
- Firefox fallback is implemented in shared CSS; Firefox itself was not exercised in this pass.

The E2E test server returned an unconfigured-provider response for its Assistant chat request. The existing response was rendered, and readiness-based retry behavior remains intact; the header no longer displays a readiness badge.

## Screenshots

- [Assistant, light desktop](screenshots/final-ui-polish/assistant-light-desktop.png)
- [Assistant, light mobile](screenshots/final-ui-polish/assistant-light-mobile.png)
- [Assistant, dark conversation](screenshots/final-ui-polish/assistant-dark-conversation.png)
- [Kidney stepper, light desktop](screenshots/final-ui-polish/kidney-stepper-light-desktop.png)

## Git

- Branch: `feature/assistant-validation-background-pass`
- Branch URL: https://github.com/MahmoudNagiubX/MDDS-2.0/tree/feature/assistant-validation-background-pass
- Implementation commit: `41086d33134640c4d3f19f84c70af9abeb55d663` (`feat(frontend): polish assistant steps and global scrollbars`)
- Screenshots/report commit: `f69f3eff72b808c23d0318326c07ed686baa28e5` (`docs(frontend): capture assistant and kidney polish evidence`)
- No backend inference, API, authentication, consent, model, landing page, or neural-background implementation was changed.
