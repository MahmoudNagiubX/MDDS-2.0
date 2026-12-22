# MDDS 2.0 — Model Training Summary

This summarizes the Phase 04–06 campaign. All five selected models were trained, frozen, reloaded in a fresh process, and inference-smoke-tested. Model files, raw/processed data, masks, checkpoints, and quality images are local under ignored `artifacts/` and `data/` paths; they are not intended for ordinary Git history.

## Selected Models

| Model | Selected checkpoint | Held-out result | Artifact size |
|---|---|---|---:|
| Cardiovascular CatBoost | 1,057 trees; threshold 0.3737 | Accuracy 0.7184, sensitivity 0.8036, specificity 0.6355, F1 0.7379, AUC 0.8046 | 1.24 MB |
| Diabetes/prediabetes CatBoost | 467 trees; threshold 0.4909 | Accuracy 0.7209, sensitivity 0.8071, specificity 0.7070, positive F1 0.4450, AUC 0.8341 | 0.56 MB |
| Kidney CatBoost | 19 trees; threshold 0.5837 | 80-test accuracy 0.9875, sensitivity 0.9783, specificity 1.0000, F1 0.9890, AUC 1.0000 | 14.5 KB |
| Brain EfficientNet-B2 | Epoch 15 of 22; argmax | Clean test accuracy 0.9522, macro F1 0.9445, OVR AUC 0.9982 | 31.28 MB |
| Brain U-Net/ResNet34 | Epoch 19; threshold 0.3 | Test mean Dice 0.8601, mean IoU 0.7868; 860 positive masks | 97.92 MB |

The diabetes classifier’s 0.7209 accuracy is below its 0.8607 majority-class baseline, while its sensitivity is 0.8071. Weighted raw scores are poorly calibrated and must not be presented as clinical probabilities. Kidney’s near-perfect metrics come from a 400-row source and an 80-row test set. The brain classification validation score was 0.9958 macro F1, while the held-out clean-test macro F1 was 0.9445. Segmentation has no negative-mask evaluation, and glioma Dice is lower (0.7614) than other tumor classes.

Brain classification was also evaluated on the original 1,000-image official BRISC partition: accuracy 0.9510 and macro F1 0.9434. The clean and official partitions overlap and are not independent replications.

## Artifact Locations

The exact model paths, SHA-256 values, schemas, split hashes, calibration/threshold metadata, limitations, and fresh-process smoke results are recorded in `configs/model_selection_manifest.json`. Detailed task results and local evaluation artifacts are in:

- `artifacts/runs/phase04/`
- `artifacts/runs/phase05/brain_classification/`
- `artifacts/runs/phase06/brain_segmentation/`
- `artifacts/evaluation/inference_smoke.json`

## Environment and Verification

- Python 3.12.10; training environment `.venv-training`.
- CatBoost 1.2.10; PyTorch 2.11.0+cu128; Torchvision 0.26.0+cu128; CUDA runtime 12.8.
- GPU: NVIDIA GeForce RTX 4050 Laptop GPU, 6 GB class; EfficientNet peak training allocation 0.86 GiB and U-Net 0.55 GiB.
- Backend test environment `.venv`: `37 passed, 4 skipped`; skips are Torch/CatBoost-dependent modules because those training dependencies are intentionally absent from the backend environment.
- Training/dataset test environment `.venv-training`: `22 passed`.
- The four Torch/CatBoost-dependent tests skipped in the backend environment passed in `.venv-training`.
- Both environments pass `pip check`; Python sources pass `compileall`.
- Fresh-process smoke tests verified all five artifact hashes, CatBoost schemas/probabilities/SHAP, EfficientNet class mapping/Grad-CAM, and U-Net output/overlay geometry.

The one-command full suite is intentionally split by environment. Running all backend and training tests in `.venv-training` fails collection for the backend modules because that environment does not install `python-dotenv`; the backend suite passes in its intended `.venv`.

## Scientific and Deployment Limits

These models are research artifacts, not clinically validated medical devices. Dataset accuracy and internal test scores do not establish prospective risk, patient-level independence, external generalization, diagnostic certainty, or clinical benefit. Future UI/API integration must preserve target meaning, class order, preprocessing, and the distinction between a raw model score and a diagnosis.

**Phase 07 readiness:** the model campaign is complete and the project can proceed to the medical assistant upgrade. Keep the above limitations visible; model integration and any clinical validation are separate work.
