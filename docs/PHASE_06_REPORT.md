# Phase 06 — Brain Tumor Segmentation Report

## Result

A binary 2D U-Net with a pretrained ResNet34 encoder was trained on the prepared BRISC image/mask pairs. The output is one tumor logit map, converted with sigmoid once for inference. Image inputs are RGB 256×256 with ImageNet normalization; masks use nearest-neighbor resizing and values 0=background, 1=tumor. Spatial transforms were shared between each image and mask.

| Split | Pairs |
|---|---:|
| Train | 3,297 |
| Validation | 530 |
| Official test | 860 |

Training used AdamW, learning rate 1e-4, weight decay 1e-4, combined 0.5 BCE-with-logits + 0.5 soft-Dice loss, ReduceLROnPlateau, batch size 4, FP16 mixed precision, and seed 42. The validation-selected checkpoint was epoch 19, with validation mean per-image Dice 0.8757 at the fixed 0.5 checkpoint-selection threshold. Training was intentionally frozen at that strong result rather than spending the full 40-epoch budget.

The probability threshold was selected from `{0.3, 0.4, 0.5, 0.6, 0.7}` using validation masks only. Threshold 0.3 gave validation mean per-image Dice 0.8765 and was frozen before test evaluation.

## Held-Out Test Results

All 860 test pairs have positive source masks. No empty/no-tumor masks were synthesized or evaluated.

| Metric | Test result at threshold 0.3 |
|---|---:|
| Mean per-image foreground Dice | 0.8601 ± 0.1816 |
| Mean per-image foreground IoU | 0.7868 |
| Global foreground Dice | 0.8835 |
| Global foreground IoU | 0.7912 |
| Pixel precision | 0.8849 |
| Pixel recall/sensitivity | 0.8820 |
| Pixel specificity | 0.9978 |

Per-class mean per-image Dice / IoU:

| Class | N | Dice | IoU |
|---|---:|---:|---:|
| Glioma | 254 | 0.7614 | 0.6691 |
| Meningioma | 306 | 0.9231 | 0.8687 |
| Pituitary | 300 | 0.8792 | 0.8028 |

The lower glioma result and 0.1816 per-image Dice standard deviation show meaningful variation across images. The model has not been validated for detecting tumor absence because the segmentation set contains no confirmed negative masks. No volume estimate is supported because these are 2D images without valid 3D voxel spacing.

## Visual Quality Check

Local five-panel overlays were generated from actual authorized BRISC test images and visually checked for alignment after mapping the 256×256 predicted masks back to 512×512 source dimensions. The three transparent examples are:

- Strong pituitary example: Dice 0.989, IoU 0.979.
- Median-ranked glioma example: Dice 0.933, IoU 0.874.
- Failure-case glioma example: Dice 0.000, IoU 0.000.

They are in `artifacts/runs/phase06/brain_segmentation/qualitative_test/`. These figures are local artifacts and are not committed.

## Artifact and Runtime

- Artifact: `artifacts/models/brain_segmentation/best_model.pt`
- Size: 97,921,467 bytes
- SHA-256: `f61f86be67a6779b909626f222dfa4e25ce69efd1444de1e521a89ad24567262`
- Encoder weights: ImageNet ResNet34 loaded through `segmentation-models-pytorch` from its `smp-hub/resnet34.imagenet` cache
- Training: 19 epochs; approximately 73.2 minutes through the completed epoch-19 checkpoint; final threshold/test/report pass took about 70 seconds
- Peak training GPU allocation: 0.55 GiB
- Fresh-process inference: RTX 4050, 5 warm-ups and 30 measured runs; median 35.32 ms, mean 34.86 ms, peak allocation 297,189,376 bytes
- Input/output smoke: `[1,3,256,256]` to finite `[1,1,256,256]` logits; sigmoid, thresholding, and source-sized overlay verified

One reporting-only pass failed because the plots directory was absent; a following pass exposed a Windows UTF-8 BOM in the timing marker. Both issues were fixed. The model checkpoint, selected threshold, and test-selection policy did not change. The final persisted test metrics are from the unchanged frozen checkpoint, and no test result was used for training decisions.

## Commands

```powershell
.\.venv-training\Scripts\python.exe -u -m model_training.brain_tumor.train_segmentation
.\.venv-training\Scripts\python.exe -u -m model_training.brain_tumor.train_segmentation --evaluate-only
.\.venv-training\Scripts\python.exe -u -m model_training.evaluate_models
```

## Limitations

- No no-tumor segmentation cases were available; absence detection is unvalidated.
- No trustworthy patient IDs are available; patient-level independence is not established.
- BRISC test evaluation is an internal dataset evaluation, not external or clinical validation.
- A segmentation mask is not a clinical diagnosis or physical-volume estimate.
