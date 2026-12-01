from app.services.patient_interpretation import patient_interpretation


def test_tabular_interpretations_are_module_specific_and_non_diagnostic():
    cardio = patient_interpretation({"module": "cardiovascular", "result": {"classification": "screen_positive"}})
    diabetes = patient_interpretation({"module": "diabetes", "result": {"classification": "screen_positive"}})
    kidney = patient_interpretation({"module": "kidney", "result": {"classification": "screen_positive"}})

    assert cardio["state"] == diabetes["state"] == kidney["state"] == "screening_finding"
    assert cardio["main_finding"] == "Heart Risk Detected"
    assert diabetes["main_finding"] == "Diabetes Detected"
    assert kidney["main_finding"] == "Kidney Concern Detected"
    assert "long-term risk" in cardio["what_it_means"]
    assert "blood test" in diabetes["what_it_means"]
    assert "stage" not in kidney["what_it_means"].lower()
    assert len({cardio["main_finding"], diabetes["main_finding"], kidney["main_finding"]}) == 3
    assert all(len(item["what_to_do_next"]) == 1 for item in (cardio, diabetes, kidney))
    assert all(len(item["what_it_means"].split()) <= 34 for item in (cardio, diabetes, kidney))
    assert all(item["important_note"] == "A screening result is not a diagnosis." for item in (cardio, diabetes, kidney))
    assert "risk" in cardio["main_finding"].lower()
    assert "diabetes" in diabetes["main_finding"].lower()
    assert "kidney" in kidney["main_finding"].lower()


def test_tabular_negative_output_does_not_rule_out_conditions():
    for module, condition, finding in (
        ("cardiovascular", "heart or blood-vessel", "No Heart Risk Detected"),
        ("diabetes", "diabetes or prediabetes", "No Diabetes Detected"),
        ("kidney", "kidney disease", "No Kidney Concern Detected"),
    ):
        interpretation = patient_interpretation({"module": module, "result": {"classification": "screen_negative"}})
        assert interpretation["state"] == "no_pattern_detected"
        assert interpretation["main_finding"] == finding
        assert condition in interpretation["what_it_means"]
        assert len(interpretation["what_to_do_next"]) == 1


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
    assert interpretation["main_finding"] == "Inconclusive — MRI Checks Disagree"
    assert "image classification flagged" in interpretation["what_it_means"].lower()
    assert "no matching region was highlighted" in interpretation["what_it_means"].lower()
    assert "0.972" not in str(interpretation)
    assert interpretation["leading_pattern"] == "Pituitary Tumor"
    assert len(interpretation["what_to_do_next"]) == 1


def test_mri_available_segmentation_without_mask_size_is_inconclusive():
    interpretation = patient_interpretation({
        "module": "brain",
        "result": {
            "predicted_class": "pituitary",
            "classification": "pattern_suggestive",
            "model_score": 0.972,
            "segmentation": {"status": "available"},
            "reliability": {"state": "screening_finding"},
        },
    })
    assert interpretation["state"] == "uncertain"
    assert interpretation["main_finding"] == "Inconclusive MRI Result"
    assert interpretation["leading_pattern"] == "Pituitary Tumor"
    assert "region details are incomplete" in interpretation["what_it_means"]
    assert "0.972" not in str(interpretation)


def test_mri_nonempty_but_conflicting_outputs_do_not_claim_empty_region():
    interpretation = patient_interpretation({
        "module": "brain",
        "result": {
            "predicted_class": "glioma",
            "segmentation": {"status": "available", "mask_pixel_count": 240},
            "reliability": {"state": "disagreement"},
        },
    })
    assert interpretation["state"] == "disagreement"
    assert interpretation["leading_pattern"] == "Glioma"
    assert "highlighted region gave a conflicting signal" in interpretation["what_it_means"]
    assert "no matching region was highlighted" not in interpretation["what_it_means"]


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
    assert interpretation["main_finding"] == "Inconclusive MRI Result"


def test_highlighted_region_does_not_override_classifier_abstention():
    interpretation = patient_interpretation({
        "module": "brain",
        "result": {
            "predicted_class": "meningioma",
            "model_score": 0.93,
            "segmentation": {"status": "available", "mask_pixel_count": 1200},
            "reliability": {"state": "uncertain", "reason": "below_validated_selective_threshold"},
        },
    })
    assert interpretation["state"] == "uncertain"
    assert interpretation["leading_pattern"] == "Meningioma"
    assert "highlighted a region" in interpretation["what_it_means"]
    assert "classification was too uncertain" in interpretation["what_it_means"]
    assert "0.93" not in str(interpretation)


def test_mri_no_tumor_category_is_not_presented_as_exclusion():
    interpretation = patient_interpretation({
        "module": "brain",
        "result": {"predicted_class": "no_tumor", "segmentation": {"status": "not_run_no_tumor_class"}},
    })
    assert interpretation["state"] == "no_pattern_detected"
    assert interpretation["main_finding"] == "No Tumor Pattern Detected"
    assert "cannot rule out" in interpretation["what_it_means"]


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
    assert interpretation["main_finding"] == "Tumor Pattern Detected — Glioma"
    assert interpretation["leading_pattern"] == "Glioma"
    assert "does not confirm" in interpretation["what_it_means"].lower()
    assert len(interpretation["what_to_do_next"]) == 1


def test_brain_positive_labels_keep_the_model_category_dynamic():
    for predicted, category in (
        ("meningioma", "Meningioma"),
        ("glioma", "Glioma"),
        ("pituitary", "Pituitary Tumor"),
    ):
        interpretation = patient_interpretation(
            {
                "module": "brain",
                "result": {
                    "predicted_class": predicted,
                    "segmentation": {"status": "available", "mask_pixel_count": 20},
                },
            }
        )
        assert interpretation["state"] == "screening_finding"
        assert interpretation["main_finding"] == f"Tumor Pattern Detected — {category}"
        assert interpretation["leading_pattern"] == category


def test_unknown_assessment_output_fails_closed():
    interpretation = patient_interpretation({"module": "kidney", "result": {"classification": "unexpected"}})
    assert interpretation["state"] == "uncertain"
    assert interpretation["main_finding"] == "Inconclusive Kidney Result"


def test_mri_invalid_mask_count_cannot_support_positive_finding():
    for count in (None, True, -10, 2.5, "NaN"):
        interpretation = patient_interpretation({
            "module": "brain",
            "result": {
                "predicted_class": "meningioma",
                "segmentation": {"status": "available", "mask_pixel_count": count},
            },
        })
        assert interpretation["state"] == "uncertain"
        assert interpretation["leading_pattern"] == "Meningioma"
