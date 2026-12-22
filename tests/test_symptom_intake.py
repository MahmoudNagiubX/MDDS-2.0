import pytest

from app.services.chatbot.medical_safety import medical_scope_response, screen_message
from app.services.chatbot.symptom_intake import symptom_intake


@pytest.mark.parametrize("message", [
    "i feel too ill", "i have a headache", "I have a fever", "I have a cough",
    "I have stomach pain", "my blood pressure is high", "I feel dizzy",
    "I feel tired all the time", "I feel nauseous", "I have a sore throat", "عندي صداع",
])
def test_ordinary_symptoms_get_one_question(message):
    response = symptom_intake(message, [])
    assert response.response_type == "clarification_required"
    assert len(response.clarifying_questions) == 1
    assert "MDDS" not in response.summary


def test_intake_followup_uses_previous_question():
    initial = symptom_intake("I have a headache", [])
    history = [{"role": "assistant", "content": initial.clarifying_questions[0]}]
    followup = symptom_intake("since yesterday", history)
    assert "affecting" in followup.clarifying_questions[0]
    assert symptom_intake("since yesterday", []) is None


@pytest.mark.parametrize("message", [
    "I have severe chest pain", "I cannot breathe properly", "I have sudden weakness on one side",
    "I have a sudden extremely severe headache", "I lost consciousness", "I had a seizure",
    "my tongue swelling just started", "I took too many pills", "مش قادر أتنفس",
])
def test_red_flags_take_priority(message):
    assert screen_message(message).response_type == "urgent_guidance"


def test_programming_request_remains_out_of_scope():
    assert medical_scope_response("Write me a Python script").response_type == "clarification_required"
