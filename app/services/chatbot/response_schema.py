"""Validated request and response models for the medical assistant API."""

from __future__ import annotations

from typing import Literal, Mapping, Sequence
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AssistantRequest(StrictModel):
    message: str = Field(min_length=1, max_length=4000)
    use_patient_context: StrictBool = False
    assessment_id: str | None = Field(default=None, max_length=36)
    conversation_history: list[dict[StrictStr, StrictStr]] = Field(default_factory=list, max_length=6)

    @field_validator("assessment_id")
    @classmethod
    def valid_assessment_id(cls, value):
        if value is None or value == "":
            return None
        try:
            return str(UUID(value))
        except (ValueError, TypeError, AttributeError) as error:
            raise ValueError("assessment_id must be a UUID.") from error

    @field_validator("conversation_history")
    @classmethod
    def safe_conversation_history(cls, value):
        if len(value) > 6:
            raise ValueError("conversation_history may contain at most six turns.")
        cleaned = []
        for turn in value:
            if not isinstance(turn, dict) or set(turn) != {"role", "content"}:
                raise ValueError("Each conversation history item must contain role and content.")
            if turn["role"] not in {"user", "assistant"} or not isinstance(turn["content"], str):
                raise ValueError("Conversation history roles and content are invalid.")
            content = turn["content"].strip()
            if not content or len(content) > 1000:
                raise ValueError("Conversation history content must be between 1 and 1,000 characters.")
            cleaned.append({"role": turn["role"], "content": content})
        return cleaned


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


class AssessmentReference(StrictModel):
    id: str = Field(min_length=1, max_length=36)
    module: Literal["cardiovascular", "diabetes", "kidney", "brain"]
    created_at: str = Field(max_length=80)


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
    assessment_reference: AssessmentReference | None = None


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
    sources_by_id = {source.id: source for source in sources}
    medications = []
    for medication in payload.medication_information:
        if medication.product_label_id or medication.product_label_title or medication.label_updated:
            label_id = medication.product_label_id
            citation_id = f"dailymed:{label_id}"
            label = sources_by_id.get(citation_id)
            if (
                not label_id
                or citation_id not in medication.source_ids
                or label is None
                or label.provider != "DailyMed"
                or label.url != f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={label_id}"
            ):
                raise ValueError("Product label metadata requires a matching DailyMed label.")
            medication = medication.model_copy(update={
                "product_label_title": label.title.removeprefix("DailyMed label: "),
                "label_updated": None,
            })
        medications.append(medication)
    return AssistantResponse(
        **payload.model_dump(exclude={"source_ids", "medication_information"}),
        medication_information=medications,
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
