# Multi-Disease Detection System 2.0

MDDS is an academic Flask research prototype with selected cardiovascular, diabetes and prediabetes, kidney, and brain MRI model workflows. Outputs are educational screening results, not confirmed diagnoses or clinically validated risk estimates.

## Windows setup

Use Python 3.12. The application and frozen model inference share one environment. For the verified RTX 4050 setup, install the CUDA-enabled model stack and Flask/API dependencies:

```powershell
py -3.12 -m venv .venv-training
.\.venv-training\Scripts\python.exe -m pip install -r requirements-training.txt
.\.venv-training\Scripts\python.exe -m pip install -r requirements-app-inference.txt
```

Copy `.env.example` to `.env` if you want local settings, then set a private `SECRET_KEY` for persistent sessions. Keep `.env` private and out of Git. The app can start without a Groq key; chatbot requests then return a service-unavailable response. If `SECRET_KEY` is empty, the app uses a temporary local key and logs a warning.

## Fresh development database

The application creates missing tables and parent directories on startup. It uses `instance/app.db` by default. The clean migration contains no original database or patient records. To initialize a new development database explicitly:

```powershell
$env:DATABASE_PATH = "$PWD\instance\app.db"
.\.venv-training\Scripts\python.exe -c "from app import create_app; create_app()"
```

`DATABASE_PATH` may point to another new SQLite file. No migration or reconciliation of the original database snapshots is included.

`MDDS_SELECTED_MODEL_DIR` optionally points to a directory containing the `artifacts/` folder; it defaults to the project root. `MDDS_MODEL_DIR` remains reserved for legacy H5/Joblib artifacts.

## Start the application

```powershell
.\.venv-training\Scripts\python.exe run.py
```

Open <http://127.0.0.1:5000/>. Set `FLASK_DEBUG=true` only for local development. `GET /api/health` checks application availability; `GET /api/ready` reports database, model, and optional assistant readiness without making an external LLM call.

## Tests

```powershell
.\.venv-training\Scripts\python.exe -m pytest -q
```

The tests use temporary SQLite databases and mock external provider/model calls where appropriate. Real-model smoke checks are separate and do not measure clinical accuracy. The original `.venv` remains available for backend regression checks; selected-model inference requires the unified `.venv-training` environment.

## Legacy model files

Model binaries are not stored in Git. The legacy H5/Joblib artifacts and the five selected Phase 04-06 artifacts remain outside ordinary Git history. A fresh clone requires the selected files described in models/README.md before inference can become ready.

See models/README.md for exact expected filenames, destinations, checksums, and safe installation requirements. Without approved files, the application still starts; affected inference is unavailable and readiness is degraded.

## Optional medical assistant

Set `GROQ_API_KEY` in the private local `.env` file to enable assistant requests. `GROQ_MODEL_ID` defaults to `openai/gpt-oss-20b`; `MEDICAL_AGENT_MAX_TOOL_ROUNDS` and `MEDICAL_AGENT_TIMEOUT_SECONDS` bound each turn. The assistant uses MedlinePlus for general health topics and DailyMed for product-specific US labels. Saved health context and assessment history are used only when the user opts in for that turn. Chat history is stored in the local SQLite `chat_logs` table after common direct identifiers are redacted. The assistant is educational software, not a clinician, diagnosis, prescription, or validated triage service.

The authenticated JSON endpoint is `POST /api/assistant/chat` with `{ "message": "...", "use_patient_context": false }`. It uses the existing Flask session and CSRF protection; same-origin clients can obtain a token from `GET /api/assistant/csrf-token` and send it in `X-CSRFToken`. Stored health profile and assessment context are available only when the user has enabled saved consent and opts in for that turn.

## Dataset preparation (Phase 03)

Dataset preparation and model inference use the Python 3.12 .venv-training environment. Raw data, prepared patient-level rows, and MRI quality-control images remain out of Git:

```powershell
.\.venv-training\Scripts\python.exe -m pip install -r requirements-training.txt
.\.venv-training\Scripts\python.exe -m pip install -r requirements-app-inference.txt
.\.venv-training\Scripts\python.exe model_training\prepare_datasets.py acquire
.\.venv-training\Scripts\python.exe model_training\prepare_datasets.py prepare
.\.venv-training\Scripts\python.exe -m pytest tests\test_dataset_preparation.py tests\test_brain_data_loaders.py -q
```

Source versions, checksums, cleaning rules, split policies, and dataset limitations are documented in [`docs/DATASETS.md`](docs/DATASETS.md). Preparation creates local files beneath `data/raw/`, `data/processed/`, and `data/manifests/`. No model training occurs in these commands.

