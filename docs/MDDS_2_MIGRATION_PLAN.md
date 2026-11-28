# MDDS 2.0 Clean Repository Migration Plan

**Status:** Approved pre-execution plan. Execution is complete; see [MDDS_2_MIGRATION_REPORT.md](MDDS_2_MIGRATION_REPORT.md) for final decisions and verification.

> Execution update: the clean copy uses the recovered working-tree `app/__init__.py`. For the eight templates, stage 2 and stage 3 were rechecked as text-identical after newline normalization, then the current marker-free recovery versions were selected where they contain Phase 02 CSRF, POST logout, and heart-input improvements. The checklist and planning-time questions below are retained as historical context; the migration report records what was completed.

## Migration target

- Repository: <https://github.com/MahmoudNagiubX/MDDS-2.0>
- Owner: `MahmoudNagiubX`
- Visibility: private
- Initial source: a curated copy in a separate clean directory after unresolved source versions are reviewed.
- Git history: start without the old `.git` directory or old repository history.

## Pre-execution readiness assessment

The plan is prepared, but a clean copy is not ready. `app/__init__.py` and eight Flask templates remain unmerged in the old index. Their worktree contents have no conflict markers, but the index still holds separate stages. The eight templates are identical between stages 2 and 3 after line-ending normalization; the app factory is not. Do not copy these conflicted files until their source versions are authorized and resolved. The two conflicted Python bytecode files are generated files and should be omitted from a curated source copy.

The live SQLite database and its three index snapshots are excluded. Model artifacts require a separate rights, size, and distribution review. No database reconciliation or model copying is included in this plan.

## A. Required source files to preserve

Use the reviewed current recovered source versions when preparing the curated copy. Do not infer that the staged version is preferred when a file also has unstaged edits.

### Flask startup, routes, and services

- `run.py`
- `app/__init__.py` — **unresolved stage choice; do not copy yet**
- `app/routes.py`
- `app/core/managers/database_manager.py`
- `app/core/managers/model_manager.py`
- `app/models/base_model.py`
- `app/models/user/user.py`
- `app/models/heart/heart_disease_model.py`
- `app/models/brain/brain_tumor_model.py`
- `app/services/__init__.py`
- `app/services/base_service.py`
- `app/services/authentication/auth_service.py`
- `app/services/prediction/prediction_service.py`
- `app/services/chatbot/chatbot_service.py`
- `app/services/report/report_service.py`
- `app/services/user_settings/user_settings_service.py`

### Existing Flask pages and static files

These eight templates are rendered by `app/routes.py` and preserve the current Flask interface. All are unmerged; stage 2 and stage 3 are identical after line-ending normalization. Their exact source paths are:

- `app/ui/pages/welcome.html` — public landing page (`routes.py:81`)
- `app/ui/pages/register.html` — registration (`routes.py:151`)
- `app/ui/pages/login.html` — login (`routes.py:180`)
- `app/ui/pages/dashboard.html` — authenticated dashboard (`routes.py:190`)
- `app/ui/pages/heart_disease.html` — heart assessment (`routes.py:254`)
- `app/ui/pages/brain_tumor.html` — brain image workflow (`routes.py:354`)
- `app/ui/pages/chatbot.html` — chatbot (`routes.py:429`)
- `app/ui/pages/settings.html` — account settings (`routes.py:454`)

Do not copy these files until the user authorizes a source version and the old index conflicts are resolved.

Resolved static source files to preserve:

- `app/ui/static/styles/main.css`
- `app/ui/static/js/app.js`
- `app/ui/static/js/interactive-grid.js`

The stylesheet path is `static/styles/main.css`; there is no `static/css/main.css` in the source tree.

### Training scripts, tests, and project documentation

- `model_training/heart_disease/train_heart_model.py`
- `model_training/brain_tumor/train_brain_model.py`
- `tests/conftest.py`
- `tests/test_app_auth.py`
- `tests/test_prediction_services.py`
- `tests/test_reports_chatbot_uploads.py`
- `README.md`
- `LICENSE`
- `requirements.txt`
- `requirements-dev.txt`
- `.env.example` — placeholder template only; never copy `.env`
- `docs/PHASE_02_REPORT.md`
- `docs/API_INVENTORY.md`
- `docs/PHASE_02_CLOSURE_AUDIT.md` — retain as dated historical evidence, not as the current recovery status
- `docs/MDDS_2_REPOSITORY_RECOVERY_REPORT.md`
- `docs/MDDS_2_MIGRATION_PLAN.md`
- `app/docs/routes_overview.md`
- `app/docs/oop_design.md`
- `app/docs/database_design.md`

Review the diagrams `app/docs/Cnn model.jpg` and `app/docs/DataBase Schema.png` for accuracy and provenance before including them.

## B. Useful but not required

- `package.json` and `package-lock.json`: the brain page currently loads GSAP from a CDN; the package files record GSAP 3.13.0 and a type package but do not define build scripts. Keep them only if the team wants local frontend dependency management, and reconcile the CDN/package versions then.
- The two app documentation diagrams listed above, subject to review.

## C. Exclude from the proposed Git repository

- `.env`, credentials, tokens, and machine-specific configuration.
- The live SQLite database and all index-stage database snapshots.
- Patient records, MRI uploads, generated private reports, and screenshots under `app/ui/uploads/` and `app/ui/static/uploads/`.
- Raw datasets under `app/data/brain_mri/` and `app/data/datasets/`.
- Python virtual environments, `node_modules/`, `__pycache__/`, `*.pyc`, build output, logs, and temporary artifacts.
- `Project Video Arabic Version.mp4` and other personal media unless separately authorized as project material.
- The old `.git` directory and its active merge state.

### Model artifact review (separate decision)

Do not copy these into the initial repository until the owners approve their provenance, distribution rights, size, and storage location:

- `app/data/saved_models/brain_tumor_cnn_multiclass.h5` (55,072,392 bytes)
- `app/data/saved_models/brain_tumor_cnn_multiclass_best.h5` (55,072,392 bytes)
- `app/data/saved_models/heart_model.pkl` (2,539,201 bytes)

## Proposed clean directory structure

```text
MDDS-2.0/
├── .env.example
├── .gitignore                 # use the proposed rules below after review
├── LICENSE
├── README.md
├── requirements.txt
├── requirements-dev.txt
├── run.py
├── app/
│   ├── __init__.py            # only after source-version decision
│   ├── routes.py
│   ├── core/managers/
│   ├── models/
│   ├── services/
│   ├── docs/
│   └── ui/
│       ├── pages/              # only after template conflicts are resolved
│       └── static/
│           ├── js/
│           └── styles/
├── model_training/
│   ├── brain_tumor/
│   └── heart_disease/
├── tests/
└── docs/
```

No empty future disease or segmentation modules are proposed. Raw data, model artifacts, and runtime storage are not part of this source tree.

## Proposed `.gitignore`

```gitignore
# Local secrets; retain only the placeholder template
.env
.env.*
!.env.example

# Python environments and generated files
.venv/
venv/
__pycache__/
*.py[cod]
.pytest_cache/
.mypy_cache/
.ruff_cache/

# Frontend dependencies and build output
node_modules/
dist/
build/

# Local database and private/runtime files
instance/*.db
instance/*.db-*
*.sqlite
*.sqlite3
instance/uploads/
app/ui/uploads/
app/ui/static/uploads/
reports/

# Raw data and model artifacts pending separate approval
app/data/datasets/
app/data/brain_mri/
app/data/saved_models/

# Local OS files and logs
.DS_Store
Thumbs.db
*.log
```

This is a proposal only; no `.gitignore` was changed for the new repository.

## Migration checklist

- [ ] User selects the `app/__init__.py` source version after reviewing the CSRF and HTML-escaping differences.
- [ ] User authorizes how to resolve the eight template index conflicts; stage 2 and stage 3 are text-identical after line-ending normalization.
- [ ] Create a new clean directory outside the active merge checkout and copy only the curated source list.
- [ ] Exclude `.git`, `.env`, databases, patient data, uploads, raw datasets, caches, and temporary files.
- [ ] Decide whether model artifacts belong in an approved artifact store; do not put them in Git before that review.
- [ ] Review docs and diagrams for accuracy, provenance, and private data.
- [ ] Review the proposed `.gitignore`, inspect the curated tree, and verify no credentials or private data are present.
- [ ] Only after separate review, initialize the new repository and decide on an initial commit/push. No initialization, commit, or push has occurred.

## Decisions requested during planning (superseded by execution)

1. Choose stage 2 or stage 3 as the starting point for `app/__init__.py`, or authorize a reviewed merge. Stage 2 matches the local recovery line but supplies an empty CSRF token and its `nl2br` filter does not escape HTML. Stage 3 escapes HTML and initializes Flask-WTF; it sets `WTF_CSRF_CHECK_DEFAULT=False`, so the intended request-validation behavior still needs review.
2. Authorize stage 2 for the eight templates, or give another source-selection policy. Their normalized contents are identical, so the difference is line endings only.
3. Decide model artifact distribution/storage and whether to retain the optional package files and diagrams.
4. Keep database reconciliation separate and provide a user-mapping/data-preservation policy before that work begins.

No files were copied, no repository was initialized, and no commit or push was made while preparing this plan.
