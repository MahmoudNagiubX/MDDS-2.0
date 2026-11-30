from __future__ import annotations

import re

from PIL import Image
from reportlab.platypus import Paragraph, Table

from app.services.report.report_service import ReportService


def _paragraph_texts(value):
    if isinstance(value, Paragraph):
        yield value.getPlainText()
    elif isinstance(value, Table):
        for row in value._cellvalues:
            yield from _paragraph_texts(row)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _paragraph_texts(item)
    elif hasattr(value, "_content"):
        yield from _paragraph_texts(value._content)


def test_result_input_summaries_exclude_dataset_demographics_and_unselected_fields():
    service = ReportService()

    diabetes_rows, _ = service._relevant_inputs(
        "diabetes",
        {
            "inputs": {
                "Age": 8,
                "Sex": 1,
                "BMI": 28,
                "HighBP": 1,
                "HighChol": 1,
                "CholCheck": 1,
                "GenHlth": 3,
                "HeartDiseaseorAttack": 0,
                "PhysActivity": 1,
                "Education": 5,
                "Income": 6,
                "MentHlth": 10,
            }
        },
    )
    diabetes_labels = {label for label, _ in diabetes_rows}
    assert "Body mass index" in diabetes_labels
    assert "High blood pressure" in diabetes_labels
    assert "General health" in diabetes_labels
    assert not diabetes_labels.intersection({"Age band", "Sex", "Education category", "Income bracket"})
    assert len(diabetes_rows) == 7

    cardio_rows, _ = service._relevant_inputs(
        "cardiovascular",
        {
            "inputs": {
                "age_years": 50,
                "gender": 1,
                "height": 170,
                "weight": 70,
                "ap_hi": 130,
                "ap_lo": 80,
                "cholesterol": 2,
                "gluc": 1,
                "smoke": 0,
                "alco": 0,
                "active": 1,
                "bmi": 24.2,
                "pulse_pressure": 50,
            }
        },
    )
    cardio_labels = {label for label, _ in cardio_rows}
    assert {"Age", "Systolic BP", "Diastolic BP", "BMI (derived)", "Cholesterol", "Glucose"}.issubset(
        cardio_labels
    )
    assert not cardio_labels.intersection({"Sex", "Height", "Weight", "Smoking"})
    assert len(cardio_rows) == 6

    kidney_rows, _ = service._relevant_inputs(
        "kidney",
        {
            "inputs": {
                "sc": 1.4,
                "bu": 32,
                "hemo": 11,
                "pcv": 34,
                "bgr": 130,
                "bp": 80,
                "sg": 1.015,
                "al": 1,
                "sod": 139,
                "age": 60,
                "rbc": "normal",
                "extra": "ignored",
            }
        },
    )
    kidney_labels = {label for label, _ in kidney_rows}
    assert "Serum creatinine" in kidney_labels
    assert "Blood urea" in kidney_labels
    assert "Sodium" not in kidney_labels
    assert "Age" not in kidney_labels
    assert len(kidney_rows) == 8


def test_report_findings_withhold_inconsistent_or_unknown_output_fields():
    service = ReportService()

    heading, _, positive = service._finding_summary(
        "cardiovascular",
        {
            "status": "complete",
            "result": {
                "classification": "screen_positive",
                "model_score": 0.32,
                "decision_threshold": 0.5,
            },
        },
    )
    assert heading == "Indeterminate - output withheld"
    assert not positive

    heading, _, positive = service._finding_summary(
        "diabetes",
        {
            "status": "complete",
            "result": {
                "classification": "unexpected_label",
                "model_score": 0.8,
                "decision_threshold": 0.5,
            },
        },
    )
    assert heading == "Indeterminate - output withheld"
    assert not positive

    heading, _, positive = service._finding_summary(
        "kidney",
        {
            "status": "complete",
            "result": {
                "classification": "screen_negative",
                "model_score": 0.2,
                "decision_threshold": 0.5,
            },
        },
    )
    assert heading == "No CKD dataset label predicted"
    assert not positive

    heading, _, positive = service._finding_summary(
        "brain",
        {
            "status": "complete",
            "result": {
                "predicted_class": "glioma",
                "classification": "pattern_suggestive",
                "model_score": 0.7,
                "class_scores": {"glioma": 0.7, "meningioma": 0.1, "pituitary": 0.1, "no_tumor": 0.1},
            },
        },
    )
    assert heading == "Glioma pattern predicted"
    assert positive


def test_brain_report_uses_top_level_empty_mask_status():
    service = ReportService()
    assessment = {
        "module": "brain",
        "status": "complete",
        "result": {
            "predicted_class": "glioma",
            "classification": "pattern_suggestive",
            "model_score": 0.9,
            "class_scores": {"glioma": 0.9, "meningioma": 0.05, "pituitary": 0.03, "no_tumor": 0.02},
        },
        "segmentation": {
            "status": "empty_mask",
            "threshold": 0.3,
            "mask_pixel_count": 0,
            "image_pixel_fraction": 0.0,
        },
        "explanation": {"status": "unavailable"},
    }
    story = service._build_brain_story(assessment, {}, 500, service._styles())
    text = " ".join(_paragraph_texts(story))
    assert "Empty mask (no region highlighted)" in text
    assert "0 pixels" in text
    assert "threshold 0.30" in text


def test_modern_reports_generate_valid_pdf_documents_for_all_modules(tmp_path):
    service = ReportService()
    common = {
        "status": "complete",
        "created_at": "2026-11-30T12:00:00+00:00",
        "model": {"architecture": "Frozen CatBoost"},
        "next_steps": ["Discuss this output with a qualified healthcare professional."],
    }
    tabular = {
        "cardiovascular": {
            "classification": "screen_positive",
            "model_score": 0.62,
            "decision_threshold": 0.5,
            "calibrated": False,
        },
        "diabetes": {
            "classification": "screen_negative",
            "model_score": 0.2,
            "decision_threshold": 0.5,
            "calibrated": False,
        },
        "kidney": {
            "classification": "screen_positive",
            "model_score": 0.7,
            "decision_threshold": 0.6,
            "calibrated": False,
        },
    }
    for module, result in tabular.items():
        data = service.generate_assessment_report(
            {
                **common,
                "id": f"{module}-12345678",
                "module": module,
                "result": result,
                "inputs": {"ap_hi": 140, "ap_lo": 90, "Age": 7, "Income": 4, "sc": 1.8, "bu": 33},
                "explanation": {"features": [{"name": "ap_hi", "contribution": 0.12}]},
            }
        ).getvalue()
        assert data.startswith(b"%PDF-")
        assert data.rstrip().endswith(b"%%EOF")
        assert 1 <= len(re.findall(rb"/Type\s*/Page\b", data)) <= 3

    original = tmp_path / "original.png"
    gradcam = tmp_path / "gradcam.png"
    Image.new("RGB", (512, 384), (128, 128, 128)).save(original)
    Image.new("RGB", (512, 384), (170, 70, 70)).save(gradcam)
    brain_data = service.generate_assessment_report(
        {
            **common,
            "id": "brain-12345678",
            "module": "brain",
            "result": {
                "predicted_class": "glioma",
                "classification": "pattern_suggestive",
                "model_score": 0.9,
                "class_scores": {"glioma": 0.9, "meningioma": 0.05, "pituitary": 0.03, "no_tumor": 0.02},
                "image": {"width": 512, "height": 384},
            },
            "segmentation": {"status": "empty_mask", "threshold": 0.3, "mask_pixel_count": 0},
            "explanation": {"status": "available"},
        },
        {"original": str(original), "gradcam_overlay": str(gradcam)},
    ).getvalue()
    assert brain_data.startswith(b"%PDF-")
    assert brain_data.rstrip().endswith(b"%%EOF")
    assert 1 <= len(re.findall(rb"/Type\s*/Page\b", brain_data)) <= 3
