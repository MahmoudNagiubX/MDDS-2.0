<div align="center">

<img src="docs/images/banner.webp" alt="MDDS 2.0: health screening with five trained models, explained in plain language" width="100%" />

# MDDS 2.0: Multi-Disease Detection System

**A web app that screens for heart disease, diabetes, kidney disease and brain tumours with five trained models, then explains each result in plain language.**

[![CI](https://github.com/MahmoudNagiubX/MDDS-2.0/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MahmoudNagiubX/MDDS-2.0/actions/workflows/ci.yml)

<img src="https://img.shields.io/badge/React-0D6E6E?style=for-the-badge&logo=react&logoColor=white" alt="React" />
<img src="https://img.shields.io/badge/Flask-0D6E6E?style=for-the-badge&logo=flask&logoColor=white" alt="Flask" />
<img src="https://img.shields.io/badge/CatBoost-0D6E6E?style=for-the-badge" alt="CatBoost" />
<img src="https://img.shields.io/badge/PyTorch-0D6E6E?style=for-the-badge&logo=pytorch&logoColor=white" alt="PyTorch" />
<img src="https://img.shields.io/badge/SQLite-0D6E6E?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />

[Screenshots](#screenshots) · [Results](#model-results) · [Architecture](#architecture) · [Run it](#run-it-locally) · [Limitations](#limitations)

</div>

> **Research prototype.** MDDS is academic software. Its results are educational, not a diagnosis, and it has not been clinically validated.

## What it does

- **Three health questionnaires.** Heart, diabetes and kidney forms check their inputs, run a CatBoost model and list the recorded details behind the result.
- **Brain MRI analysis.** One model classifies a 2D slice, a second outlines the suspicious region, and Grad-CAM shows where the classifier looked.
- **PDF reports and history.** Every result is saved to the user's account and can be downloaded or deleted.
- **Medical assistant.** An optional chat, run through Groq, answers general questions using MedlinePlus and DailyMed. It sees a user's health profile only if they opt in for that message.

## Screenshots

Captured from the running app with made-up patient details.

<p align="center"><img src="docs/images/landing.webp" alt="MDDS 2.0 landing page with the headline Medical insight, with context" width="920" /></p>

| Overview | Heart result |
|---|---|
| ![Overview page with saved assessments and vital signs](docs/images/dashboard.webp) | ![Heart screening result with an explanation, next step and recorded details](docs/images/heart-result.webp) |
| **MRI viewer** | **Medical assistant** |
| ![MRI viewer with the segmented region highlighted in red](docs/images/mri-viewer.webp) | ![Medical assistant start screen with suggested questions](docs/images/assistant.webp) |

<p align="center"><img src="docs/images/mobile-dashboard.webp" alt="Overview page on a phone" width="260" /></p>

The MRI slice comes from the [BRISC 2025](https://doi.org/10.1038/s41597-026-06753-y) research dataset, whose Kaggle page lists it under CC BY 4.0.

## Model results

Measured once on held-out test data. Full details are in the [training summary](docs/MODEL_TRAINING_SUMMARY.md).

| Model | Task | Held-out result |
|---|---|---|
| CatBoost | Heart disease | Accuracy 0.718, sensitivity 0.804, AUC 0.805 |
| CatBoost | Diabetes or prediabetes | Accuracy 0.721, sensitivity 0.807, AUC 0.834 |
| CatBoost | Kidney disease | Accuracy 0.988 on only 80 test records |
| EfficientNet-B2 | Tumour type (4 classes) | Accuracy 0.952, macro F1 0.945 |
| U-Net with ResNet-34 | Tumour outline | Mean Dice 0.860 |

The diabetes model was later reduced from 21 to 13 inputs. The table shows the original version; the [optimisation report](docs/DIABETES_KIDNEY_FEATURE_OPTIMIZATION_REPORT.md) covers the one now in use.

## Architecture

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#e3f3f2','primaryTextColor':'#1b1f24','primaryBorderColor':'#0d6e6e','lineColor':'#0d6e6e','edgeLabelBackground':'#ffffff'}}}%%
flowchart LR
    U[Browser] --> R[React app]
    R -->|session + CSRF token| F[Flask API]
    F --> T[CatBoost models<br/>heart, diabetes, kidney]
    F --> M[PyTorch models<br/>MRI class and outline]
    F --> P[PDF reports]
    F --> D[(SQLite)]
    F -.optional.-> G[Groq assistant]
    G -.-> S[MedlinePlus and DailyMed]
```

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite, Recharts, Motion |
| Backend | Python 3.12, Flask, SQLite, ReportLab |
| Models | CatBoost, PyTorch, segmentation-models-pytorch |
| Tests | pytest, Vitest, Playwright |

Each model file's size and SHA-256 are checked against [the manifest](configs/model_selection_manifest.json) before it loads.

## Run it locally

You need Python 3.12 and Node.js 24. These steps run everything except MRI analysis.

```bash
git clone https://github.com/MahmoudNagiubX/MDDS-2.0.git
cd MDDS-2.0
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements-demo.txt
python scripts/fetch_demo_models.py
cd frontend && npm ci && npm run build && cd ..
python run.py
```

Open <http://127.0.0.1:5000/>.

**Settings.** Copy `.env.example` to `.env` to set a permanent `SECRET_KEY` or a `GROQ_API_KEY` for the assistant. Keep `.env` out of Git.

**MRI analysis.** Install `requirements-training.txt` and place the two PyTorch files as described in [models/README.md](models/README.md). They aren't published. Without them, the MRI page reports that the model is unavailable and the rest of the app works.

### Run the tests

```bash
pip install pytest
python -m pytest -q
cd frontend && npm test
```

CI installs the imaging libraries too, so it runs every backend test.

## Public demo

The [Dockerfile](Dockerfile) and [render.yaml](render.yaml) describe a small demo with the three questionnaires. It tells visitors to use made-up details, limits sign-in attempts, and erases accounts and results at every restart.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/MahmoudNagiubX/MDDS-2.0)

## Limitations

- **Not clinically validated.** The test data comes from public datasets, not from patients seen in practice.
- **Small kidney dataset.** It has 400 records, so the near-perfect score is unlikely to hold elsewhere.
- **Diabetes accuracy is below the 0.861 you'd get by always answering "no".** The model trades accuracy for catching more likely cases.
- **MRI patients can't be told apart.** The dataset has no reliable patient IDs, so scans from one person may appear in both training and test data.
- **Scores aren't probabilities.** The app hides raw scores for that reason.

Dataset sources and licences are listed in [docs/DATASETS.md](docs/DATASETS.md). The heart dataset's page doesn't state a licence.

## Author

[Mahmoud Nagiub](https://github.com/MahmoudNagiubX), Software Engineering student at the Egyptian Chinese University. MDDS 2.0 replaces an earlier version of the same project.
