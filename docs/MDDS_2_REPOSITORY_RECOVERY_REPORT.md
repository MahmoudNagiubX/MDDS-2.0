# MDDS 2.0 Repository Recovery Report

> Historical snapshot: this report records the recovery audit before the clean migration. For the completed migration and current publication state, see [MDDS_2_MIGRATION_REPORT.md](MDDS_2_MIGRATION_REPORT.md).

Date: 2026-11-28

## Current status

**PASS WITH LIMITATIONS.** The authorized actual CSS conflict is resolved from the verified stage 2 bytes. The remaining unmerged paths are the 11 non-database files inventoried below and `instance/app.db`. The database remains untouched. A separate clean migration plan is prepared, but no files have been copied and the new repository remains intentionally empty.

## Backup

- Location: `C:\Users\mahmo\Documents\MDDS_Backups\MDDS_Full_Backup_20261128_175125`
- Verified before earlier conflict changes: 40,135 files and 2,761,506,800 bytes in both source and backup; Robocopy reported 0 failed files.
- Backup contains `.git`, the active merge/index state, hidden files, `.env`, models, uploads, reports, docs, and untracked content. `.env` values were not displayed.
- The database worktree file and all three index-stage blobs match the recorded backup checksums below.

## CSS conflict resolution

The requested `app/ui/static/css/main.css` path does not exist. The actual unresolved stylesheet was `app/ui/static/styles/main.css`.

- Stage 2 and stage 3 were independently read from the index and compared after normalizing CRLF/LF endings; normalized contents were identical.
- The exact 14,936 stage 2 bytes were restored and only `app/ui/static/styles/main.css` was staged.
- Stage 2 SHA-256: `9c175888c114b242604a9623d6058654c2b4bda9191b6b87591d6f9c32674251`
- Stage 3 SHA-256: `2bd6605bb75577a0ed305ffc6a49df0fbc22d2cbb5ec3994341878c5885f1842`
- The restored file matches the resolved index entry, is non-empty, and has no conflict markers. A structural delimiter, comment, and string check passed. No CSS parser or linter is installed, so a full CSS parser check was not run.
- No other stylesheet was changed. The pre-existing staged deletion `app/ui/styles/main.css` remains intact.

## Remaining 11 non-database conflicts

All paths below remain unmerged. Text-file marker checks reflect the current worktree. A marker-free worktree does not resolve its separate Git index stages.

| Exact path | File type | Stages | Worktree markers | Stages 2/3 identical after EOL normalization? | Feature dependency | Required for current Flask migration? | Recommended source | Risk | Class |
|---|---|---:|---|---|---|---|---|---|---|
| `app/__init__.py` | Python app factory | 1, 2, 3 | No | No | Creates Flask app, template/static paths, Jinja helper, database initialization, and blueprint registration | Yes; startup-critical | Stage 2 as the local recovery baseline, pending user decision. Stage 3 has safer HTML escaping and initializes Flask-WTF; review its CSRF settings before choosing. | High: stage 2 emits an empty CSRF token and its `nl2br` filter marks unescaped text safe. Stage 3 escapes text, but sets `WTF_CSRF_CHECK_DEFAULT=False`; enforcement behavior needs review. | **D. Requires user decision** |
| `app/__pycache__/__init__.cpython-313.pyc` | CPython 3.13 bytecode | 1, 2, 3 | N/A (binary) | No; binary bytes differ | Generated cache for the app factory | No | Neither; omit from migration and let Python regenerate it | Low at runtime, but stale/interpreter-specific bytecode should not be distributed | **C. Legacy/obsolete** |
| `app/__pycache__/routes.cpython-313.pyc` | CPython 3.13 bytecode | 1, 2, 3 | N/A (binary) | No; binary bytes differ | Generated cache for route code | No | Neither; omit from migration and let Python regenerate it | Low at runtime, but stale/interpreter-specific bytecode should not be distributed | **C. Legacy/obsolete** |
| `app/ui/pages/brain_tumor.html` | Jinja/HTML template | 1, 2, 3 | No | Yes | Brain MRI upload/prediction page; `routes.py:354` | Yes, to preserve the existing Flask UI | Stage 2; content is the same except line endings | Very low; no semantic difference found | **A. Required** |
| `app/ui/pages/chatbot.html` | Jinja/HTML template | 1, 2, 3 | No | Yes | Chat interface; `routes.py:429` | Yes, to preserve the existing Flask UI | Stage 2; content is the same except line endings | Very low; no semantic difference found | **A. Required** |
| `app/ui/pages/dashboard.html` | Jinja/HTML template | 1, 2, 3 | No | Yes | Authenticated dashboard; `routes.py:190` | Yes, to preserve the existing Flask UI | Stage 2; content is the same except line endings | Very low; no semantic difference found | **A. Required** |
| `app/ui/pages/heart_disease.html` | Jinja/HTML template | 1, 2, 3 | No | Yes | Heart assessment page; `routes.py:254` | Yes, to preserve the existing Flask UI | Stage 2; content is the same except line endings | Very low; no semantic difference found | **A. Required** |
| `app/ui/pages/login.html` | Jinja/HTML template | 1, 2, 3 | No | Yes | Login form; `routes.py:180` | Yes, to preserve authentication UI | Stage 2; content is the same except line endings | Very low; no semantic difference found | **A. Required** |
| `app/ui/pages/register.html` | Jinja/HTML template | 1, 2, 3 | No | Yes | Registration form; `routes.py:151` | Yes, to preserve authentication UI | Stage 2; content is the same except line endings | Very low; no semantic difference found | **A. Required** |
| `app/ui/pages/settings.html` | Jinja/HTML template | 1, 2, 3 | No | Yes | Account settings; `routes.py:454` | Yes, to preserve the existing Flask UI | Stage 2; content is the same except line endings | Very low; no semantic difference found | **A. Required** |
| `app/ui/pages/welcome.html` | Jinja/HTML template | 1, 2, 3 | No | Yes | Public landing page; `routes.py:81` | Yes, to preserve the existing Flask UI | Stage 2; content is the same except line endings | Very low; no semantic difference found | **A. Required** |

No remaining conflict was modified. The stylesheet, both JavaScript files, and all 11 listed paths account for the non-database conflict review; only the explicitly authorized CSS and JavaScript paths have been resolved.

## Database preservation

No database file was opened through SQLite, migrated, staged, replaced, or otherwise modified. There are three index snapshots plus the worktree file:

| Snapshot | Exact source | SHA-256 |
|---|---|---|
| Worktree | `instance/app.db` | `0f28ef4a869dadabaaa23d11e219d133dfe737e3d27fa7811656df5e2f6e7ad4` |
| Index stage 1 | `instance/app.db` stage 1 blob | `7666d87199dfd9e33a33f37e7412b91264bffedb9b2199b1c64f339b86d7d1ce` |
| Index stage 2 | `instance/app.db` stage 2 blob | `6b72833e05f22fca8874a5c147aef305038184ad9e09e97a21a40a83c71d6d65` |
| Index stage 3 | `instance/app.db` stage 3 blob | `caa108fda608a2068764ecd52335dad362fb19993e0adc626a29cffd826464df` |

These four hashes remain consistent with the verified backup. No canonical snapshot has been selected; reconciliation remains separate and requires an explicit user/data-mapping policy.

## Original repository state

- Branch: `main`; active merge remains in progress with `MERGE_HEAD` `4e74ffe81cf20f211ca24e427fa42b3ef085acf3`.
- Original `origin` remains `https://github.com/MahmoudNagiubX/Multi-Disease-Detection-Application.git`.
- The expected prior `Multi-Disease-Detection-System` repository has unrelated history: the verified comparison found no merge base, 12 local-only commits, and 17 expected-repository-only commits.
- `.env` remains modified and was not read or exposed. The existing staged deletion remains unchanged.
- Existing staged, unstaged, and untracked work was preserved. No commit, push, pull, reset, clean, rebase, merge continuation/abort, branch switch, or remote change occurred.

## New repository verification

- URL: <https://github.com/MahmoudNagiubX/MDDS-2.0>
- Owner: `MahmoudNagiubX`; visibility: private.
- Authenticated GitHub account: `MahmoudNagiubX`.
- The repository was created empty and has received no source, README, license, `.gitignore`, commit, or push. Follow-up API verification confirmed size 0 and zero branches.

## Curated migration plan

The exact source inventory, proposed structure, exclusion policy, `.gitignore`, checklist, and review gates are in [MDDS_2_MIGRATION_PLAN.md](MDDS_2_MIGRATION_PLAN.md). No migration directory or source copy has been created.

The proposed source preserves Flask startup/routes, authentication, prediction, report and chatbot services, existing pages/static files, training scripts, tests, requirements, configuration template, and reviewed documentation. It excludes `.env`, all SQLite versions, private uploads/reports, raw datasets, virtual environments, caches, temporary artifacts, and personal media. The three saved model artifacts require separate rights/size/storage review before inclusion.

## Outstanding user decisions

1. Select or authorize a reviewed merge for `app/__init__.py`; stage 2 preserves the local recovery baseline, while stage 3 includes output escaping and Flask-WTF initialization whose validation configuration needs review.
2. Authorize stage 2 for the eight templates, or choose another resolution policy. Their normalized text is identical; they remain unresolved because no resolution was authorized.
3. Decide whether the three model artifacts belong in Git or an approved artifact store, and review the app documentation diagrams and optional Node package files.
4. Provide a user-mapping and data-preservation policy before any database reconciliation.
5. Review the curated migration copy before any initialization, initial commit, or push to the new repository.

**Migration readiness:** planning is complete; source transfer is not ready while the app factory and templates remain unmerged and model/document decisions are pending. Database reconciliation remains separate. Phase 03 has not started.
