"""Plain-language interpretations shared by result APIs, reports, and assistant tools.

These messages describe the selected model's screening output only. They do not
turn a screening label into a diagnosis or interpret raw scores as clinical risk.
"""

from __future__ import annotations

from typing import Any, Mapping


def _brain_interpretation(result: Mapping[str, Any]) -> dict[str, Any]:
    reliability = result.get("reliability")
    reliability = reliability if isinstance(reliability, Mapping) else {}
    state = reliability.get("state")
    predicted = result.get("predicted_class")
    predicted = predicted if isinstance(predicted, str) else None
    segmentation = result.get("segmentation")
    segmentation = segmentation if isinstance(segmentation, Mapping) else {}
    segmentation_status = segmentation.get("status")
    category = {"glioma": "Glioma", "meningioma": "Meningioma", "pituitary": "Pituitary tumor"}.get(
        predicted
    )

    if state == "unsupported":
        return {
            "state": "unsupported",
            "main_finding": "This image is outside the supported input checks.",
            "what_it_means": "This check cannot reliably assess this type of image.",
            "what_to_do_next": ["Use a supported 2D brain MRI slice or ask a radiologist to review the scan."],
            "important_note": None,
        }
    if state == "poor_quality":
        return {
            "state": "poor_quality",
            "main_finding": "The image quality was not sufficient for a reliable review.",
            "what_it_means": "This check could not assess the image reliably.",
            "what_to_do_next": ["Use a clearer supported MRI image or ask a radiologist to review the scan."],
            "important_note": None,
        }
    if state == "uncertain":
        return {
            "state": "uncertain",
            "main_finding": "This MRI image could not be interpreted reliably.",
            "what_it_means": "The image result is too uncertain to summarize as a finding.",
            "what_to_do_next": ["Have the MRI reviewed by a radiologist."],
            "important_note": "This image check is not a diagnosis.",
        }
    if state == "disagreement" or (
        state is None
        and predicted in {"glioma", "meningioma", "pituitary"}
        and segmentation_status != "available"
    ):
        empty_mask = segmentation_status == "empty_mask"
        explanation = (
            "The classifier flagged a pattern, but segmentation did not highlight a region."
            if empty_mask
            else "The classifier flagged a pattern, but a segmentation result was unavailable."
        )
        return {
            "state": "disagreement",
            "leading_pattern": category,
            "main_finding": "The image result is inconclusive.",
            "what_it_means": explanation + " This result cannot confirm or rule out a tumor.",
            "what_to_do_next": ["Have the MRI reviewed by a radiologist."],
            "important_note": "An empty highlighted region does not rule out a tumor." if empty_mask else None,
        }
    if predicted == "no_tumor":
        return {
            "state": "no_pattern_detected",
            "main_finding": "The image check did not flag one of the tumor patterns it looks for.",
            "what_it_means": "A clear result on this one image does not rule out a tumor or another brain condition. A radiologist should review the full MRI.",
            "what_to_do_next": ["Follow the radiologist's interpretation, especially if you have symptoms or concerns."],
            "important_note": None,
        }
    if predicted in {"glioma", "meningioma", "pituitary"} and segmentation_status == "available":
        findings = {
            "glioma": "The image check flagged a pattern associated with glioma, a type of brain tumor.",
            "meningioma": "The image check flagged a pattern associated with meningioma, a growth that can develop around the brain.",
            "pituitary": "The image check flagged a pattern associated with a tumor near the pituitary gland.",
        }
        return {
            "state": "screening_finding",
            "main_finding": findings[predicted],
            "what_it_means": "A separate image check also highlighted a region. This does not confirm that a tumor is present; a radiologist needs to review the full scan.",
            "what_to_do_next": ["Have the MRI and highlighted region reviewed by a radiologist."],
            "important_note": "The highlighted region is a model output, not a confirmed tumor boundary.",
        }
    return {
        "state": "uncertain",
        "main_finding": "This MRI image could not be interpreted reliably.",
        "what_it_means": "The stored image output does not meet the conditions for a patient-facing summary.",
        "what_to_do_next": ["Have the MRI reviewed by a radiologist."],
        "important_note": None,
    }


def patient_interpretation(assessment: Mapping[str, Any]) -> dict[str, Any]:
    """Return the same bounded, concise patient interpretation for any assessment."""
    module = assessment.get("module")
    result = assessment.get("result")
    result = result if isinstance(result, Mapping) else {}

    if module == "brain":
        return _brain_interpretation(result)

    positive = result.get("classification") == "screen_positive"
    negative = result.get("classification") == "screen_negative"
    if not (positive or negative):
        return {
            "state": "uncertain",
            "main_finding": "A reliable summary is not available for this assessment.",
            "what_it_means": "The saved output does not match a supported result category.",
            "what_to_do_next": ["Review the assessment with a healthcare professional."],
            "important_note": None,
        }

    interpretation_keys = {
        "cardiovascular": ("cardiovascular", "cardiovascular"),
        "diabetes": ("diabetes-related", "diabetes"),
        "kidney": ("kidney-health", "chronic kidney disease"),
    }
    model_name, explanation_key = interpretation_keys.get(str(module), (None, None))
    if model_name is None:
        return {
            "state": "uncertain",
            "main_finding": "A reliable summary is not available for this assessment.",
            "what_it_means": "The saved output does not match a supported assessment type.",
            "what_to_do_next": ["Review the assessment with a healthcare professional."],
            "important_note": None,
        }

    if positive:
        explanations = {
            "cardiovascular": "Some of the heart-health details you entered matched a pattern flagged for review. This check does not diagnose heart disease or estimate your 10-year risk.",
            "diabetes": "Your answers flagged a pattern linked with diabetes or prediabetes. This survey cannot tell whether you have either condition; blood tests are used to evaluate them.",
            "chronic kidney disease": "The kidney-health details you entered matched a pattern flagged for review. This check does not diagnose kidney disease or estimate kidney function or stage.",
        }
        next_steps = {
            "cardiovascular": ["Discuss your recorded blood pressure and cholesterol readings with a healthcare professional."],
            "diabetes": ["Ask a healthcare professional whether confirmatory blood tests are appropriate."],
            "chronic kidney disease": ["Ask a healthcare professional whether standard kidney tests are appropriate."],
        }
        return {
            "state": "screening_finding",
            "main_finding": {
                "cardiovascular": "A heart-health pattern was flagged for review.",
                "diabetes": "Your answers flagged a diabetes-related pattern.",
                "kidney": "A kidney-health pattern was flagged for review.",
            }[str(module)],
            "what_it_means": explanations[explanation_key],
            "what_to_do_next": next_steps[explanation_key],
            "important_note": None,
        }

    explanations = {
        "cardiovascular": "This check did not flag a heart-health pattern. It cannot rule out heart or blood-vessel conditions.",
        "diabetes": "Your answers did not flag a diabetes-related pattern. This result cannot rule out diabetes or prediabetes.",
        "chronic kidney disease": "This check did not flag a kidney-health pattern. It cannot rule out kidney disease.",
    }
    return {
        "state": "no_pattern_detected",
        "main_finding": {
            "cardiovascular": "This check did not flag a heart-health pattern.",
            "diabetes": "Your answers did not flag a diabetes-related pattern.",
            "kidney": "This check did not flag a kidney-health pattern.",
        }[str(module)],
        "what_it_means": explanations[explanation_key],
        "what_to_do_next": ["Continue routine care and discuss any symptoms or concerns with a healthcare professional."],
        "important_note": None,
    }
