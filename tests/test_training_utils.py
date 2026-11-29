import numpy as np
import pytest

from model_training.training_utils import (
    binary_metrics,
    multiclass_metrics,
    per_image_segmentation_scores,
    segmentation_metrics,
    select_sensitivity_threshold,
    select_segmentation_threshold,
)


def test_screening_threshold_uses_only_scores_and_meets_sensitivity_target():
    truth = np.asarray([0, 0, 1, 1, 1, 0])
    probability = np.asarray([0.1, 0.4, 0.5, 0.7, 0.9, 0.2])
    selected = select_sensitivity_threshold(truth, probability, target_sensitivity=0.8)

    metrics = binary_metrics(truth, probability, selected["threshold"])

    assert selected["selection_rule"].startswith("highest threshold")
    assert metrics["sensitivity_recall_positive"] >= 0.8
    assert metrics["roc_auc"] is not None
    assert metrics["average_precision"] is not None
    assert metrics["brier_score_raw_model_probability"] >= 0


def test_binary_metrics_return_fixed_label_order_and_small_sample_intervals():
    result = binary_metrics([0, 0, 1, 1], [0.1, 0.8, 0.4, 0.9], threshold=0.5)

    assert result["confusion_matrix_labels_0_1"] == [[1, 1], [1, 1]]
    assert result["accuracy_95_ci_wilson"] is not None
    assert 0 <= result["expected_calibration_error_15_bins"] <= 1


def test_multiclass_metrics_use_explicit_class_order():
    truth = [0, 1, 2, 3]
    probabilities = np.eye(4, dtype=float) * 0.9 + 0.025

    result = multiclass_metrics(truth, probabilities, class_count=4)

    assert result["sample_count"] == 4
    assert result["accuracy"] == pytest.approx(1.0)
    assert result["macro_f1"] == pytest.approx(1.0)
    assert len(result["confusion_matrix_labels_class_index"]) == 4
    assert set(result["per_class"]) == {"0", "1", "2", "3"}


def test_empty_mask_metric_policy_and_threshold_selection_are_defined():
    probabilities = np.asarray(
        [
            [[[0.0, 0.1], [0.1, 0.0]]],
            [[[0.8, 0.8], [0.0, 0.0]]],
        ],
        dtype=float,
    )
    masks = np.asarray(
        [
            [[[0, 0], [0, 0]]],
            [[[1, 1], [0, 0]]],
        ],
        dtype=np.uint8,
    )

    dice, iou = per_image_segmentation_scores(probabilities, masks, threshold=0.5)
    assert dice.tolist() == pytest.approx([1.0, 1.0])
    assert iou.tolist() == pytest.approx([1.0, 1.0])

    selected = select_segmentation_threshold(probabilities, masks)
    metrics = segmentation_metrics(probabilities, masks, selected["threshold"])
    assert selected["threshold"] in {0.3, 0.4, 0.5, 0.6, 0.7}
    assert metrics["sample_count"] == 2
    assert metrics["empty_target_images"] == 1
    assert metrics["foreground_positive_mask_count"] == 1


def test_invalid_probability_input_is_rejected():
    with pytest.raises(ValueError, match="finite values"):
        binary_metrics([0, 1], [np.nan, 0.8])
