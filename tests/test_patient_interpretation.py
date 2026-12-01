from app.services.patient_interpretation import patient_interpretation


def test_tabular_interpretations_are_module_specific_and_non_diagnostic():
    cardio = patient_interpretation({"module": "cardiovascular", "result": {"classification": "screen_positive"}})
    diabetes = patient_interpretation({"module": "diabetes", "result": {"classification": "screen_positive"}})
    kidney = patient_interpretation({"module": "kidney", "result": {"classification": "screen_positive"}})

    assert cardio["state"] == diabetes["state"] == kidney["state"] == "screening_finding"
    assert "10-year" in cardio["what_it_means"]
    assert "blood tests" in diabetes["what_it_means"]
    assert "stage" in kidney["what_it_means"]
    assert len({cardio["main_finding"], diabetes["main_finding"], kidney["main_finding"]}) == 3
    assert all(item["what_to_do_next"] for item in (cardio, diabetes, kidney))
    assert "10-year" not in cardio["main_finding"]
    assert "diabetes" in diabetes["main_finding"].lower()
    assert "kidney" in kidney["main_finding"].lower()


def test_tabular_negative_output_does_not_rule_out_conditions():
    for module, condition in (
        ("cardiovascular", "heart or blood-vessel"),
        ("diabetes", "diabetes or prediabetes"),
        ("kidney", "kidney disease"),
    ):
        interpretation = patient_interpretation({"module": module, "result": {"classification": "screen_negative"}})
        assert interpretation["state"] == "no_pattern_detected"
        assert condition in interpretation["what_it_means"]


def test_mri_high_score_and_empty_mask_are_inconclusive():
    interpretation = patient_interpretation({
        "module": "brain",
        "result": {
            "predicted_class": "pituitary",
            "classification": "pattern_suggestive",
            "model_score": 0.972,
            "segmentation": {"status": "empty_mask", "mask_pixel_count": 0},
            "reliability": {"state": "disagreement"},
        },
    })
    assert interpretation["state"] == "disagreement"
    assert interpretation["main_finding"] == "The image result is inconclusive."
    assert "does not rule out" in interpretation["important_note"]
    assert "0.972" not in str(interpretation)
    assert "pituitary" not in interpretation["main_finding"].lower()
    assert interpretation["leading_pattern"] == "Pituitary tumor"


def test_mri_low_classifier_score_is_uncertain_even_when_segmentation_is_empty():
    interpretation = patient_interpretation({
        "module": "brain",
        "result": {
            "predicted_class": "pituitary",
            "segmentation": {"status": "empty_mask", "mask_pixel_count": 0},
            "reliability": {"state": "uncertain", "reason": "below_validated_selective_threshold"},
        },
    })
    assert interpretation["state"] == "uncertain"
    assert interpretation["main_finding"] == "This MRI image could not be interpreted reliably."


def test_mri_no_tumor_category_is_not_presented_as_exclusion():
    interpretation = patient_interpretation({
        "module": "brain",
        "result": {"predicted_class": "no_tumor", "segmentation": {"status": "not_run_no_tumor_class"}},
    })
    assert interpretation["state"] == "no_pattern_detected"
    assert "does not rule out" in interpretation["what_it_means"]


def test_brain_positive_result_explains_class_and_limits_overlay_claim():
    interpretation = patient_interpretation({
        "module": "brain",
        "result": {
            "predicted_class": "glioma",
            "reliability": {"state": "supported"},
            "segmentation": {"status": "available", "mask_pixel_count": 35},
        },
    })
    assert interpretation["state"] == "screening_finding"
    assert "glioma" in interpretation["main_finding"].lower()
    assert "type of brain tumor" in interpretation["main_finding"].lower()
    assert "does not confirm" in interpretation["what_it_means"].lower()


def test_unknown_assessment_output_fails_closed():
    interpretation = patient_interpretation({"module": "kidney", "result": {"classification": "unexpected"}})
    assert interpretation["state"] == "uncertain"
    assert "reliable summary is not available" in interpretation["main_finding"].lower()
