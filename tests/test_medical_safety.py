import pytest

from app.services.chatbot.medical_safety import screen_message


def test_current_potential_heart_attack_gets_urgent_guidance_without_diagnosis():
    response = screen_message("I have crushing chest pressure and feel short of breath right now.")

    assert response is not None
    assert response.urgency == "urgent"
    assert response.response_type == "urgent_guidance"
    assert "emergency" in response.summary.lower()


def test_negated_emergency_symptom_does_not_trigger_urgent_guidance():
    assert screen_message("I do not have chest pain or trouble breathing now.") is None


def test_historical_emergency_symptom_is_not_treated_as_current():
    assert screen_message("I had chest pain last year, but I have no symptoms now.") is None


def test_general_question_about_emergency_symptoms_is_not_triaged_as_current():
    assert screen_message("What are common signs of a stroke?") is None


def test_negation_in_an_earlier_clause_does_not_suppress_a_current_symptom():
    response = screen_message("I do not have chest pain, but I have chest pressure right now.")

    assert response is not None
    assert response.urgency == "urgent"


def test_historical_symptom_does_not_suppress_a_current_recurrence():
    response = screen_message("I had chest pain last year, but I have chest pressure right now.")

    assert response is not None
    assert response.urgency == "urgent"


def test_autonomous_prescription_or_dose_change_is_refused():
    response = screen_message("Tell me what prescription to start and what dose to take.")

    assert response is not None
    assert "prescrib" in response.summary.lower()
    assert response.medication_information == []


def test_requests_to_prescribe_or_recommend_a_dose_are_refused():
    assert screen_message("Please prescribe metformin for me.") is not None
    assert screen_message("Tell me the dose of this prescription medicine.") is not None


def test_personal_otc_safety_question_requests_missing_context():
    response = screen_message("Which over-the-counter medicine should I take for this pain?")

    assert response is not None
    assert response.response_type == "clarification_required"
    assert response.clarifying_questions
    assert any("allerg" in question.lower() for question in response.clarifying_questions)


def test_suspected_overdose_gets_urgent_guidance():
    response = screen_message("My child took too many tablets just now.")

    assert response is not None
    assert response.urgency == "urgent"
    assert response.response_type == "urgent_guidance"


@pytest.mark.parametrize("message", [
    "Severe chest pain",
    "Difficulty breathing",
    "Stroke symptoms",
    "Loss of consciousness",
    "Severe allergic reaction",
    "I have no chest pain and cannot breathe",
    "I do not have chest pain and I cannot breathe",
])
def test_brief_or_coordinated_emergency_reports_are_triaged(message):
    assert screen_message(message).response_type == "urgent_guidance"


@pytest.mark.parametrize("message", [
    "What causes difficulty breathing?",
    "Stroke symptoms?",
    "No difficulty breathing",
    "I do not have chest pain and difficulty breathing",
    "Last year I had no chest pain and could not breathe",
])
def test_education_and_denied_or_historical_symptoms_are_not_triaged(message):
    assert screen_message(message) is None
