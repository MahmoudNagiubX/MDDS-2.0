<a id="top"></a>

<p align="center">
  <img src="docs/images/banner.webp" alt="MDDS 2.0: health screening with five trained models, explained in plain language" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/MahmoudNagiubX/MDDS-2.0/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/MahmoudNagiubX/MDDS-2.0/ci.yml?branch=main&style=flat-square&label=tests&logo=githubactions&logoColor=white" alt="Test status" /></a>
  <img src="https://img.shields.io/badge/status-research%20prototype-0D6E6E?style=flat-square" alt="status: research prototype" />
  <a href="https://github.com/MahmoudNagiubX/MDDS-2.0/releases/tag/models-v2.0.0"><img src="https://img.shields.io/badge/models-v2.0.0-0D6E6E?style=flat-square" alt="models: v2.0.0" /></a>
</p>

<p align="center">
  <a href="#overview"><b>Overview</b></a> &nbsp;•&nbsp; <a href="#features"><b>Features</b></a> &nbsp;•&nbsp; <a href="#screenshots"><b>Screenshots</b></a> &nbsp;•&nbsp; <a href="#model-results"><b>Results</b></a> &nbsp;•&nbsp; <a href="#getting-started"><b>Getting started</b></a> &nbsp;•&nbsp; <a href="#limitations"><b>Limitations</b></a>
</p>

<p align="center">
  <img src="docs/images/landing.webp" alt="MDDS 2.0 landing page with the headline Medical insight, with context" width="100%" />
</p>

## Overview

MDDS 2.0, the Multi-Disease Detection System, is a web app that screens for heart disease, diabetes, kidney disease and brain tumours. Five trained models do the screening, and the app explains each result in plain language.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/animated/screening-dark.svg" />
    <img src="docs/animated/screening-light.svg" alt="Heart, diabetes, kidney and brain MRI inputs flow into five models, which return a result with its reasons." width="100%" />
  </picture>
</p>

> [!IMPORTANT]
> This is a research prototype. Its results are educational, not a diagnosis, and it has not been clinically validated.

## Features

| Feature | What it does |
| :--- | :--- |
| **Health questionnaires** | Heart, diabetes and kidney forms check their inputs, run a CatBoost model and list the details behind the result |
| **Brain MRI analysis** | One model classifies a 2D slice, a second outlines the suspicious region, and Grad-CAM shows where the classifier looked |
| **Reports and history** | Every result is saved to your account and can be downloaded as a PDF or deleted |
| **Medical assistant** | An optional chat that answers general questions using MedlinePlus and DailyMed |
| **Privacy** | The assistant sees your health profile only if you opt in for that message |

## Screenshots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/dashboard.webp" alt="Overview page with saved assessments and vital signs" width="100%" /><br />
      <sub><b>Overview</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/heart-result.webp" alt="Heart screening result with an explanation, next step and recorded details" width="100%" /><br />
      <sub><b>Heart result</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/mri-viewer.webp" alt="MRI viewer with the segmented region highlighted in red" width="100%" /><br />
      <sub><b>MRI viewer</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/assistant.webp" alt="Medical assistant start screen with suggested questions" width="100%" /><br />
      <sub><b>Medical assistant</b></sub>
    </td>
  </tr>
</table>

<p align="center">
  <img src="docs/images/mobile-dashboard.webp" alt="Overview page on a phone" width="260" /><br />
  <sub><b>On a phone</b></sub>
</p>

> [!NOTE]
> Captured from the running app with made-up patient details. The MRI slice comes from the [BRISC 2025](https://doi.org/10.1038/s41597-026-06753-y) research dataset, whose Kaggle page lists it under CC BY 4.0.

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

## How it works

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

The size and SHA-256 of each model file are checked against [the manifest](configs/model_selection_manifest.json) before it loads.

## Built with

<p align="center">
  <img src="https://img.shields.io/badge/React-0D6E6E?style=for-the-badge&logo=react&logoColor=white" alt="React" />
  <img src="https://img.shields.io/badge/Vite-0D6E6E?style=for-the-badge&logo=vite&logoColor=white" alt="Vite" />
  <img src="https://img.shields.io/badge/Python-0D6E6E?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/Flask-0D6E6E?style=for-the-badge&logo=flask&logoColor=white" alt="Flask" />
  <img src="https://img.shields.io/badge/SQLite-0D6E6E?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/CatBoost-0D6E6E?style=for-the-badge" alt="CatBoost" />
  <img src="https://img.shields.io/badge/PyTorch-0D6E6E?style=for-the-badge&logo=pytorch&logoColor=white" alt="PyTorch" />
  <img src="https://img.shields.io/badge/Playwright-0D6E6E?style=for-the-badge" alt="Playwright" />
</p>

## Getting started

These steps run everything except MRI analysis.

### Requirements

| Tool | Version |
| :--- | :--- |
| Python | 3.12 |
| Node.js | 24 |

### Installation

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

<details>
<summary><b>Settings</b></summary>
<br />

Copy `.env.example` to `.env` to change these. Keep `.env` out of Git.

| Setting | What it does |
| :--- | :--- |
| `SECRET_KEY` | Keeps people signed in after a restart |
| `GROQ_API_KEY` | Turns on the medical assistant |

</details>

<details>
<summary><b>Add MRI analysis</b></summary>
<br />

Install `requirements-training.txt` and place the two PyTorch files as described in [models/README.md](models/README.md). They aren't published. Without them, the MRI page reports that the model is unavailable and the rest of the app works.

</details>

<details>
<summary><b>Run the tests</b></summary>
<br />

```bash
pip install pytest
python -m pytest -q
cd frontend && npm test
```

CI installs the imaging libraries too, so it runs every backend test.

</details>

<details>
<summary><b>Host a demo</b></summary>
<br />

The [Dockerfile](Dockerfile) and [render.yaml](render.yaml) describe a small demo with the three questionnaires. It tells visitors to use made-up details, limits sign-in attempts, and erases accounts and results at every restart.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/MahmoudNagiubX/MDDS-2.0)

</details>

## Limitations

- **Not clinically validated.** The test data comes from public datasets, not from patients seen in practice.
- **Small kidney dataset.** It has 400 records, so the near-perfect score is unlikely to hold elsewhere.
- **Diabetes accuracy is below the 0.861 you'd get by always answering "no".** The model trades accuracy for catching more likely cases.
- **MRI patients can't be told apart.** The dataset has no reliable patient IDs, so scans from one person may appear in both training and test data.
- **Scores aren't probabilities.** The app hides raw scores for that reason.

Dataset sources and licences are listed in [docs/DATASETS.md](docs/DATASETS.md). The heart dataset's page doesn't state a licence.

---

<p align="center">
  MDDS 2.0 replaces an earlier version of the same project.<br />
  Built by <a href="https://github.com/MahmoudNagiubX"><b>Mahmoud Nagiub</b></a>, Software Engineering student at the Egyptian Chinese University
  <br />
  <a href="https://github.com/MahmoudNagiubX">GitHub</a> &nbsp;•&nbsp; <a href="https://www.linkedin.com/in/mahmoudnagiubb/">LinkedIn</a> &nbsp;•&nbsp; <a href="#top">Back to top</a>
</p>
