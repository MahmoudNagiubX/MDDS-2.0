"""Concise patient-facing interpretations shared by APIs, reports, and assistant tools.

These statements describe the selected model's screening output only. They do
not turn a screening label into a diagnosis or interpret raw scores as clinical
risk.
"""

from __future__ import annotations

from typing import Any, Mapping


_BRAIN_CATEGORIES = {
    "glioma": "Glioma",
    "meningioma": "Meningioma",
    "pituitary": "Pituitary Tumor",
}

_INCONCLUSIVE_FINDINGS = {
    "cardiovascular": "Inconclusive Heart Result",
    "diabetes": "Inconclusive Diabetes Result",
    "kidney": "Inconclusive Kidney Result",
    "brain": "Inconclusive MRI Result",
}


def _inconclusive_finding(module: Any) -> str:
    return _INCONCLUSIVE_FINDINGS.get(str(module or "").lower(), "Inconclusive Result")


def _summary(
    state: str,
    finding: str,
    meaning: str,
    next_step: str,
    *,
    note: str | None = None,
    leading_pattern: str | None = None,
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "state": state,
        "main_finding": finding,
        "what_it_means": meaning,
        "what_to_do_next": [next_step],
        "important_note": note,
    }
    if leading_pattern:
        summary["leading_pattern"] = leading_pattern
    return summary


def _brain_interpretation(result: Mapping[str, Any]) -> dict[str, Any]:
    reliability = result.get("reliability")
    reliability = reliability if isinstance(reliability, Mapping) else {}
    state = reliability.get("state")
    predicted = result.get("predicted_class")
    predicted = predicted if isinstance(predicted, str) else None
    segmentation = result.get("segmentation")
    segmentation = segmentation if isinstance(segmentation, Mapping) else {}
    segmentation_status = segmentation.get("status")
    mask_pixels = segmentation.get("mask_pixel_count")
    try:
        count = float(mask_pixels) if mask_pixels is not None and not isinstance(mask_pixels, bool) else -1.0
        valid_count = count >= 0 and count.is_integer()
        empty_mask = segmentation_status == "empty_mask" or (
            segmentation_status == "available" and valid_count and count == 0
        )
        nonempty_mask = segmentation_status == "available" and valid_count and count > 0
    except (TypeError, ValueError, OverflowError):
        empty_mask = segmentation_status == "empty_mask"
        nonempty_mask = False

    category = _BRAIN_CATEGORIES.get(predicted or "")
    next_step = "Have the full MRI reviewed by a radiologist."

    if state == "unsupported":
        return _summary(
            "unsupported",
            _inconclusive_finding("brain"),
            "This image did not meet the checks needed for a reliable brain MRI review.",
            "Use a supported brain MRI image or ask a radiologist to review the scan.",
        )
    if state == "poor_quality":
        return _summary(
            "poor_quality",
            _inconclusive_finding("brain"),
            "The image quality was too limited for a reliable review.",
            "Use a clearer MRI image or ask a radiologist to review the scan.",
        )
    if state == "uncertain":
        meaning = "The available image checks do not support a reliable conclusion."
        if reliability.get("reason") == "below_validated_selective_threshold":
            meaning = (
                "The region check highlighted a region, but the image classification was too uncertain for a reliable result."
                if nonempty_mask
                else "The image classification was too uncertain for a reliable result."
            )
        return _summary(
            "uncertain",
            _inconclusive_finding("brain"),
            meaning,
            next_step,
            leading_pattern=category,
        )

    checks_conflict = state == "disagreement" or (
        predicted in _BRAIN_CATEGORIES and empty_mask
    ) or (predicted == "no_tumor" and nonempty_mask)
    if checks_conflict:
        if predicted in _BRAIN_CATEGORIES:
            if empty_mask:
                detail = f"The image classification flagged a possible {category.lower()} finding, but no matching region was highlighted."
            elif nonempty_mask:
                detail = f"The image classification flagged a possible {category.lower()} finding, but the highlighted region gave a conflicting signal."
            else:
                detail = f"The image classification flagged a possible {category.lower()} finding, but the region check was unavailable."
        else:
            detail = "The image classification and region check gave conflicting signals."
        return _summary(
            "disagreement",
            "Inconclusive — MRI Checks Disagree" if empty_mask or nonempty_mask else _inconclusive_finding("brain"),
            f"{detail} The automated checks do not confirm or rule out a tumor.",
            next_step,
            leading_pattern=category,
        )

    if predicted == "no_tumor":
        if segmentation_status == "available" and not (empty_mask or nonempty_mask):
            return _summary(
                "uncertain",
                _inconclusive_finding("brain"),
                "The saved region details are missing or invalid, so the checks cannot be compared.",
                next_step,
            )
        return _summary(
            "no_pattern_detected",
            "No Tumor Pattern Detected",
            "This slice did not flag one of the tumor types checked, but a single image cannot rule out a tumor or another brain condition.",
            next_step,
        )

    if predicted in _BRAIN_CATEGORIES and segmentation_status == "available" and nonempty_mask:
        return _summary(
            "screening_finding",
            f"Tumor Pattern Detected — {category}",
            f"The MRI checks flagged a possible {category} finding on this slice; this does not confirm a tumor.",
            next_step,
            note="This screening result is not a confirmed diagnosis.",
            leading_pattern=category,
        )

    meaning = "The saved image output does not support a reliable patient-facing summary."
    if predicted in _BRAIN_CATEGORIES and segmentation_status == "available":
        meaning = "The classification flagged a possible " + category + " finding, but the saved region details are incomplete. This result cannot confirm or rule out a tumor."
    return _summary(
        "uncertain",
        _inconclusive_finding("brain"),
        meaning,
        next_step,
        leading_pattern=category if predicted in _BRAIN_CATEGORIES else None,
    )


def patient_interpretation(assessment: Mapping[str, Any]) -> dict[str, Any]:
    """Return a short, model-specific summary without exposing technical scores."""
    module = assessment.get("module")
    result = assessment.get("result")
    result = result if isinstance(result, Mapping) else {}

    if module == "brain":
        return _brain_interpretation(result)

    positive = result.get("classification") == "screen_positive"
    negative = result.get("classification") == "screen_negative"
    if not (positive or negative):
        return _summary(
            "uncertain",
            _inconclusive_finding(module),
            "This saved output cannot be matched to a supported result category.",
            "Review the assessment with a healthcare professional.",
        )

    messages = {
        "cardiovascular": {
            True: (
                "Heart Risk Detected",
                "This screening found a heart-health concern for review; it does not confirm heart disease or estimate long-term risk.",
                "Review your blood pressure and cholesterol with a healthcare professional.",
            ),
            False: (
                "No Heart Risk Detected",
                "This screen did not flag a heart concern, but it cannot rule out heart or blood-vessel conditions.",
                "Discuss your routine heart-health checks with a healthcare professional.",
            ),
        },
        "diabetes": {
            True: (
                "Diabetes Detected",
                "This screening result needs confirmation with blood testing and is not a diagnosis.",
                "Ask a healthcare professional about blood-sugar testing.",
            ),
            False: (
                "No Diabetes Detected",
                "This survey did not flag diabetes, but it cannot rule out diabetes or prediabetes.",
                "Follow routine screening advice from a healthcare professional.",
            ),
        },
        "kidney": {
            True: (
                "Kidney Concern Detected",
                "This screening found information that needs review; it does not diagnose kidney disease or measure kidney function.",
                "Review recent blood and urine tests with a healthcare professional.",
            ),
            False: (
                "No Kidney Concern Detected",
                "This screening did not flag a kidney concern, but it cannot rule out kidney disease.",
                "Continue routine kidney checks if your clinician recommends them.",
            ),
        },
    }
    selected = messages.get(str(module))
    if selected is None:
        return _summary(
            "uncertain",
            _inconclusive_finding(module),
            "This saved output cannot be matched to a supported assessment type.",
            "Review the assessment with a healthcare professional.",
        )

    finding, meaning, next_step = selected[positive]
    return _summary(
        "screening_finding" if positive else "no_pattern_detected",
        finding,
        meaning,
        next_step,
        note="A screening result is not a diagnosis.",
    )
