# Phase 05 — Brain Tumor Classification Report

## Result

EfficientNet-B2 was initialized from the official Torchvision ImageNet-1K V1 weights and fine-tuned with a four-class head. The verified class mapping was preserved:

```json
{"0":"glioma","1":"meningioma","2":"no_tumor","3":"pituitary"}
```

The prepared BRISC split contained 4,191 training images, 703 validation images, 984 duplicate-controlled clean-test images, and 1,000 images in the official test partition. The two test manifests overlap and are reported separately, not averaged.

Preprocessing uses full-frame RGB resize to 260×260 and ImageNet normalization. Training used conservative affine/intensity augmentation; validation and test transforms are deterministic. Training had three frozen-backbone head warm-up epochs, then end-to-end AdamW fine-tuning with FP16. Validation macro F1 selected the checkpoint. Training stopped after 22 epochs by seven-epoch patience; the frozen best checkpoint is epoch 15 with validation macro F1 0.9958. Training used seed 42, batch size 8, and at most 35 epochs.

## Held-Out Evaluation

| Test partition | N | Accuracy | Macro precision | Macro recall | Macro F1 | Weighted F1 | OVR macro AUC | Brier | ECE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Duplicate-controlled clean, primary | 984 | 0.9522 | 0.9384 | 0.9595 | 0.9445 | 0.9525 | 0.9982 | 0.0820 | 0.0406 |
| Original official partition | 1,000 | 0.9510 | 0.9366 | 0.9596 | 0.9434 | 0.9514 | 0.9981 | 0.0844 | 0.0420 |

Per-class precision / recall / F1:

| Class | Clean test | Official test |
|---|---|---|
| Glioma | 0.9805 / 0.9921 / 0.9862 | 0.9805 / 0.9921 / 0.9863 |
| Meningioma | 0.9920 / 0.8459 / 0.9131 | 0.9923 / 0.8464 / 0.9136 |
| No tumor | 0.7943 / 1.0000 / 0.8854 | 0.7865 / 1.0000 / 0.8805 |
| Pituitary | 0.9868 / 1.0000 / 0.9934 | 0.9868 / 1.0000 / 0.9934 |

The largest class-specific weakness is meningioma recall (about 0.846); the no-tumor class has perfect recall in these partitions but lower precision (about 0.79). Validation performance was near-perfect and higher than held-out performance, so the generalization gap is reported explicitly. The source provides no trustworthy patient identifiers; duplicate control does not establish patient-level independence.

Raw softmax reliability was measured, but no calibration mapping was fitted. Scores are model outputs, not clinical confidence. The class mapping must remain consistent across training and future inference.

## Grad-CAM

Grad-CAM uses the final EfficientNet feature block and generated seven validation-only examples. Fresh-process smoke testing produced a finite normalized 260×260 heatmap and a saved image overlay. Grad-CAM is a coarse attention visualization, not a segmentation mask or clinical explanation. A warning about converting a gradient-bearing scalar was fixed by detaching the map before normalization; the subsequent smoke test passed without that warning.

## Artifact and Runtime

- Artifact: `artifacts/models/brain_classification/best_model.pt`
- Size: 31,283,283 bytes
- SHA-256: `5cd851bac9cbc14d81b45827ca4c6f8b856e24a253d5847040461a6fd38f6bc7`
- Best checkpoint: epoch 15; validation macro F1 0.9958; validation loss 0.0391
- Training: 22 epochs; early stop after epoch 22; approximately 93.3 minutes end-to-end wall time, including a checkpoint-safe restart and final evaluation
- Peak training GPU allocation: 0.86 GiB
- Fresh-process inference: RTX 4050, 5 warm-ups and 30 measured runs; median 74.33 ms, mean 75.58 ms, peak allocation 128,645,632 bytes
- Weights: Torchvision `efficientnet_b2_rwightman-c35c1473.pth` (ImageNet-1K V1)

The first eleven epochs used PyTorch’s 14-thread default; resumed epochs 12–22 used a four-thread intra-op cap after sustained CPU oversubscription was observed. The model, data, and split were unchanged. CUDA RNG restoration was corrected to move saved RNG-state tensors to CPU before restoring them.

The output-only evaluation had to be rerun after a missing plots-directory error. The selected checkpoint and model configuration did not change, and test results were not used for tuning.

## Commands

```powershell
.\.venv-training\Scripts\python.exe -u -m model_training.brain_tumor.train_efficientnet_b2
.\.venv-training\Scripts\python.exe -u -m model_training.evaluate_models
```

## Limitations

- No patient-level separation can be claimed because trustworthy patient IDs are absent.
- Official and clean test sets overlap; they are not independent replications.
- Meningioma recall is lower than the other classes.
- No clinical validation has been performed; the model is a research classification artifact.
