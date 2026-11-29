"""Validated request and response models for the medical assistant API."""

from __future__ import annotations

from typing import Literal, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AssistantRequest(StrictModel):
    message: str = Field(min_length=1, max_length=4000)
    use_patient_context: StrictBool = False


class MedicationInformation(StrictModel):
    generic_name: str
    brand_names: list[str]
    medication_class: str | None
    common_uses: list[str]
    important_precautions: list[str]
    prescription_status: Literal["prescription", "otc", "unknown"]
    source_ids: list[str]
    product_label_id: str | None
    product_label_title: str | None
    label_updated: str | None


class AssistantSource(StrictModel):
    id: str
    title: str
    url: str
    provider: str
    retrieved_at: str


class AssistantResponsePayload(StrictModel):
    """Fields produced by the model. Citations are IDs, never model-written URLs."""

    status: Literal["success", "insufficient_evidence", "service_unavailable"]
    response_type: Literal[
        "medical_information",
        "clarification_required",
        "medication_information",
        "assessment_explanation",
        "urgent_guidance",
        "insufficient_evidence",
        "service_unavailable",
    ]
    urgency: Literal["routine", "urgent"]
    summary: str = Field(min_length=1, max_length=1600)
    clarifying_questions: list[str]
    key_points: list[str]
    medication_information: list[MedicationInformation]
    next_steps: list[str]
    warning_signs: list[str]
    source_ids: list[str]
    limitations: list[str]

    @field_validator(
        "clarifying_questions",
        "key_points",
        "medication_information",
        "next_steps",
        "warning_signs",
        "source_ids",
        "limitations",
    )
    @classmethod
    def bound_list_sizes(cls, value):
        if len(value) > 8:
            raise ValueError("A response section may contain at most 8 items.")
        return value


class AssistantResponse(StrictModel):
    """Public, stable response contract; all source metadata is server supplied."""

    status: Literal["success", "insufficient_evidence", "service_unavailable"]
    response_type: Literal[
        "medical_information",
        "clarification_required",
        "medication_information",
        "assessment_explanation",
        "urgent_guidance",
        "insufficient_evidence",
        "service_unavailable",
    ]
    urgency: Literal["routine", "urgent"]
    summary: str = Field(min_length=1, max_length=1600)
    clarifying_questions: list[str] = Field(default_factory=list)
    key_points: list[str] = Field(default_factory=list)
    medication_information: list[MedicationInformation] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    warning_signs: list[str] = Field(default_factory=list)
    sources: list[AssistantSource] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)


def response_from_payload(
    payload: AssistantResponsePayload,
    evidence_sources: Mapping[str, Mapping[str, str]],
    tools_used: Sequence[str],
) -> AssistantResponse:
    """Resolve model-provided citation IDs to exact metadata retrieved by tools."""
    referenced_ids = list(payload.source_ids)
    for medication in payload.medication_information:
        referenced_ids.extend(medication.source_ids)

    unknown_ids = sorted(set(referenced_ids) - set(evidence_sources))
    if unknown_ids:
        raise ValueError("Response referenced source IDs that were not retrieved.")

    unique_ids = list(dict.fromkeys(referenced_ids))
    sources = [AssistantSource.model_validate(evidence_sources[source_id]) for source_id in unique_ids]
    return AssistantResponse(
        **payload.model_dump(exclude={"source_ids"}),
        sources=sources,
        tools_used=list(dict.fromkeys(tools_used)),
    )


def safe_response(
    summary: str,
    *,
    response_type: str = "service_unavailable",
    status: str = "service_unavailable",
    urgency: str = "routine",
    clarifying_questions: list[str] | None = None,
    key_points: list[str] | None = None,
    next_steps: list[str] | None = None,
    warning_signs: list[str] | None = None,
    limitations: list[str] | None = None,
) -> AssistantResponse:
    """Create a typed response for deterministic safety and failure paths."""
    return AssistantResponse(
        status=status,
        response_type=response_type,
        urgency=urgency,
        summary=summary,
        clarifying_questions=clarifying_questions or [],
        key_points=key_points or [],
        medication_information=[],
        next_steps=next_steps or [],
        warning_signs=warning_signs or [],
        sources=[],
        limitations=limitations or [],
        tools_used=[],
    )
