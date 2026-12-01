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
    elif hasattr(value, "title") and hasattr(value, "caption"):
        yield value.title
        yield value.caption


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
    assert "Albumin" not in kidney_labels
    assert "Sodium" not in kidney_labels
    assert "Age" not in kidney_labels
    assert len(kidney_rows) == 7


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
    assert heading == "Inconclusive Heart Result"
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
    assert heading == "Inconclusive Diabetes Result"
    assert not positive

    heading, _, positive = service._finding_summary(
        "cardiovascular",
        {
            "status": "complete",
            "result": {
                "classification": "screen_negative",
                "model_score": 0.2,
                "decision_threshold": 0.5,
            },
        },
    )
    assert heading == "No Heart Risk Detected"
    assert not positive

    heading, meaning, positive = service._finding_summary(
        "diabetes",
        {
            "status": "complete",
            "result": {
                "classification": "screen_negative",
                "model_score": 0.2,
                "decision_threshold": 0.5,
            },
        },
    )
    assert heading == "No Diabetes Detected"
    assert "cannot rule out diabetes" in meaning.lower()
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
    assert heading == "No Kidney Concern Detected"
    assert not positive

    # Legacy brain tumor prediction with missing/unavailable or empty segmentation resolves as inconclusive/disagreement
    heading, meaning, positive = service._finding_summary(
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
    assert heading == "Inconclusive MRI Result"
    assert "reliable patient-facing summary" in meaning.lower()
    assert not positive

    empty_seg_tumor = service._resolve_patient_interpretation(
        {
            "module": "brain",
            "status": "complete",
            "result": {
                "predicted_class": "pituitary",
                "classification": "pattern_suggestive",
                "model_score": 0.85,
                "class_scores": {"pituitary": 0.85, "glioma": 0.05, "meningioma": 0.05, "no_tumor": 0.05},
            },
            "segmentation": {"status": "empty_mask", "mask_pixel_count": 0},
        }
    )
    assert empty_seg_tumor["state"] == "disagreement"
    assert empty_seg_tumor["main_finding"] == "Inconclusive — MRI Checks Disagree"
    assert empty_seg_tumor["leading_pattern"] == "Pituitary Tumor"
    assert "pituitary tumor finding" in empty_seg_tumor["what_it_means"].lower()

    # Non-empty available segmentation allows everyday-worded screening finding with visual-aid caveat
    heading, meaning, positive = service._finding_summary(
        "brain",
        {
            "status": "complete",
            "result": {
                "predicted_class": "meningioma",
                "classification": "pattern_suggestive",
                "model_score": 0.7,
                "class_scores": {"meningioma": 0.7, "glioma": 0.1, "pituitary": 0.1, "no_tumor": 0.1},
            },
            "segmentation": {"status": "available", "mask_pixel_count": 320},
        },
    )
    assert heading == "Tumor Pattern Detected — Meningioma"
    assert "does not confirm a tumor" in meaning.lower()
    assert positive

    incomplete_segmentation = service._resolve_patient_interpretation(
        {
            "module": "brain",
            "status": "complete",
            "result": {
                "predicted_class": "pituitary",
                "classification": "pattern_suggestive",
                "model_score": 0.972,
                "class_scores": {"pituitary": 0.972, "glioma": 0.012, "meningioma": 0.01, "no_tumor": 0.006},
                "reliability": {"state": "screening_finding"},
                "segmentation": {"status": "available"},
            },
            # An overlay file without its recorded mask count cannot prove that
            # the segmentation is non-empty.
            "assets": [{"asset_type": "segmentation_overlay"}],
        }
    )
    assert incomplete_segmentation["state"] == "uncertain"
    assert incomplete_segmentation["leading_pattern"] == "Pituitary Tumor"
    assert "incomplete" in incomplete_segmentation["what_it_means"].lower()

    no_tumor_interp = service._resolve_patient_interpretation(
        {
            "module": "brain",
            "status": "complete",
            "result": {
                "predicted_class": "no_tumor",
                "classification": "no_tumor_pattern_predicted",
                "model_score": 0.91,
                "class_scores": {"no_tumor": 0.91, "glioma": 0.04, "meningioma": 0.03, "pituitary": 0.02},
            },
        }
    )
    assert no_tumor_interp["state"] == "no_pattern_detected"
    assert no_tumor_interp["main_finding"] == "No Tumor Pattern Detected"
    assert "cannot rule out a tumor" in no_tumor_interp["what_it_means"].lower()


def test_brain_report_uses_top_level_empty_mask_status_without_technical_metrics():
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
    assert "Image attention" in text
    assert "Grad-CAM" not in text
    assert "Attention view" not in text
    assert "No region highlighted" in text
    assert "No matching region was highlighted" in text
    assert "0.30" not in text
    assert "0 pixels" not in text
    assert "U-Net" not in text
    assert "EfficientNet" not in text


def test_report_uses_patient_interpretation_and_omits_scores_thresholds_and_shap():
    service = ReportService()
    assessment = {
        "id": "cardio-pi-1234",
        "module": "cardiovascular",
        "status": "complete",
        "created_at": "2026-11-30T12:00:00+00:00",
        "inputs": {"age_years": 52, "ap_hi": 144, "ap_lo": 92},
        "result": {"classification": "screen_positive", "model_score": 0.742, "decision_threshold": 0.3737},
        "explanation": {"features": [{"name": "ap_hi", "contribution": 0.285}]},
        "patient_interpretation": {
            "state": "screening_finding",
            "main_finding": "Cardiovascular check flagged for doctor follow-up",
            "what_it_means": "Your blood pressure and health details matched a screening pattern worth discussing.",
            "what_to_do_next": ["Share your recent blood pressure readings with your doctor."],
            "important_note": "This summary is not a medical diagnosis.",
        },
    }
    summary_story = service._build_summary_and_steps(
        service._resolve_patient_interpretation(assessment),
        500,
        service._styles(),
    )
    summary_text = " ".join(_paragraph_texts(summary_story))
    assert "Heart Risk Detected" in summary_text
    assert "This screening found a heart-health concern for review" in summary_text
    assert "Review your blood pressure and cholesterol" in summary_text
    assert "0.742" not in summary_text
    assert "0.3737" not in summary_text
    assert "0.285" not in summary_text
    assert "SHAP" not in summary_text

    # Current interpretation is reconstructed from validated MRI output.
    brain_disagree = {
        "id": "brain-pi-disagree",
        "module": "brain",
        "status": "complete",
        "created_at": "2026-11-30T12:00:00+00:00",
        "result": {"predicted_class": "glioma", "model_score": 0.61},
        "patient_interpretation": {
            "state": "disagreement",
            "main_finding": "Automated MRI checks gave mixed signals",
            "what_it_means": "Automated checks did not agree clearly on this slice.",
            "what_to_do_next": ["Have a radiologist review the full MRI scan."],
            "important_note": "Only a specialist can interpret your MRI scan.",
        },
    }
    brain_summary_text = " ".join(
        _paragraph_texts(
            service._build_summary_and_steps(
                service._resolve_patient_interpretation(brain_disagree),
                500,
                service._styles(),
            )
        )
    )
    assert "Inconclusive MRI Result" in brain_summary_text
    assert "Classifier Result: Glioma" in brain_summary_text
    assert "0.61" not in brain_summary_text


def test_report_limitations_are_concise_and_conditional():
    service = ReportService()
    styles = service._styles()

    # 1. Ordinary tabular assessment carries one concise limitation note.
    tabular_plain = {
        "id": "cardio-plain-1",
        "module": "cardiovascular",
        "status": "complete",
        "result": {"classification": "screen_positive", "model_score": 0.72, "decision_threshold": 0.5},
        "patient_interpretation": {
            "state": "screening_finding",
            "main_finding": "Cardiovascular screening finding noted",
            "what_it_means": "Review blood pressure with your clinician. Screening is not a diagnosis.",
            "what_to_do_next": ["Share readings at your appointment."],
            "important_note": None,
        },
    }
    plain_card = service._build_limitations_card(
        "cardiovascular",
        tabular_plain,
        service._resolve_patient_interpretation(tabular_plain),
        500,
        styles,
    )
    assert plain_card is not None
    assert "not a diagnosis" in " ".join(_paragraph_texts(plain_card)).lower()

    # Legacy ordinary tabular assessment also omits repeated generic disclaimer card
    tabular_legacy = {
        "id": "diab-legacy-1",
        "module": "diabetes",
        "status": "complete",
        "result": {"classification": "screen_negative", "model_score": 0.2, "decision_threshold": 0.5},
    }
    legacy_card = service._build_limitations_card(
        "diabetes",
        tabular_legacy,
        service._resolve_patient_interpretation(tabular_legacy),
        500,
        styles,
    )
    assert legacy_card is not None
    assert "not a diagnosis" in " ".join(_paragraph_texts(legacy_card)).lower()

    # 2. Canonical important_note is preserved concisely without appending generic boilerplate
    tabular_with_note = {
        "id": "kidney-note-1",
        "module": "kidney",
        "status": "complete",
        "patient_interpretation": {
            "state": "screening_finding",
            "main_finding": "Kidney health screening finding noted",
            "what_it_means": "Discuss lab trends with your doctor.",
            "what_to_do_next": ["Ask about eGFR testing."],
            "important_note": "Ask a doctor to confirm with clinical eGFR and urine albumin tests.",
        },
    }
    note_card = service._build_limitations_card(
        "kidney",
        tabular_with_note,
        service._resolve_patient_interpretation(tabular_with_note),
        500,
        styles,
    )
    assert note_card is not None
    note_text = " ".join(_paragraph_texts(note_card))
    assert "Ask a doctor to confirm with clinical eGFR and urine albumin tests." in note_text
    assert "informational only" not in note_text.lower()

    # 3. Uncertain / poor_quality / unsupported results without important_note include a concise scope note
    poor_quality_brain = {
        "id": "brain-poor-1",
        "module": "brain",
        "status": "complete",
        "patient_interpretation": {
            "state": "poor_quality",
            "main_finding": "Uploaded image quality is not suitable for reliable review",
            "what_it_means": "Image blur prevented a clear screening check.",
            "what_to_do_next": ["Submit a clearer 2D MRI slice."],
            "important_note": None,
        },
    }
    poor_card = service._build_limitations_card(
        "brain",
        poor_quality_brain,
        service._resolve_patient_interpretation(poor_quality_brain),
        500,
        styles,
    )
    assert poor_card is not None
    assert "quality" in " ".join(_paragraph_texts(poor_card)).lower()

    # 4. MRI disagreement and empty mask preserve clinically meaningful limitations
    empty_mask_brain = {
        "id": "brain-empty-1",
        "module": "brain",
        "status": "complete",
        "segmentation": {"status": "empty_mask", "mask_pixel_count": 0},
        "patient_interpretation": {
            "state": "screening_finding",
            "main_finding": "Automated MRI screening finding noted",
            "what_it_means": "Have a radiologist review your original scan.",
            "what_to_do_next": ["Share the scan study with your doctor."],
            "important_note": None,
        },
    }
    empty_card = service._build_limitations_card(
        "brain",
        empty_mask_brain,
        service._resolve_patient_interpretation(empty_mask_brain),
        500,
        styles,
    )
    assert empty_card is None

    disagree_brain = {
        "id": "brain-disagree-1",
        "module": "brain",
        "status": "complete",
        "patient_interpretation": {
            "state": "disagreement",
            "main_finding": "Automated MRI checks gave mixed signals",
            "what_it_means": "Checks did not agree on this slice.",
            "what_to_do_next": ["Consult a radiologist."],
            "important_note": None,
        },
    }
    disagree_card = service._build_limitations_card(
        "brain",
        disagree_brain,
        service._resolve_patient_interpretation(disagree_brain),
        500,
        styles,
    )
    assert disagree_card is None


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
    seg = tmp_path / "seg.png"
    Image.new("RGB", (512, 384), (128, 128, 128)).save(original)
    Image.new("RGB", (512, 384), (170, 70, 70)).save(gradcam)
    Image.new("RGB", (512, 384), (200, 60, 60)).save(seg)
    brain_assessment = {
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
        "segmentation": {"status": "available", "threshold": 0.3, "mask_pixel_count": 420},
        "explanation": {"status": "available"},
    }
    brain_assets = {"original": str(original), "gradcam_overlay": str(gradcam), "segmentation_overlay": str(seg)}
    brain_story_text = " ".join(_paragraph_texts(service._build_brain_story(brain_assessment, brain_assets, 500, service._styles())))
    assert "Image attention" in brain_story_text
    assert "Shows areas the image check focused on; does not outline a lesion." in brain_story_text
    assert "Grad-CAM" not in brain_story_text
    assert "Attention view" not in brain_story_text

    brain_data = service.generate_assessment_report(brain_assessment, brain_assets).getvalue()
    assert brain_data.startswith(b"%PDF-")
    assert brain_data.rstrip().endswith(b"%%EOF")
    assert 1 <= len(re.findall(rb"/Type\s*/Page\b", brain_data)) <= 3
