"""Small deterministic safeguards that run before and after model use."""

from __future__ import annotations

import re

from app.services.chatbot.response_schema import AssistantResponse, safe_response


_URGENT_PATTERNS = (
    re.compile(r"\b(?:chest pain|chest pressure|chest tightness|heart attack)\b", re.I),
    re.compile(
        r"\b(?:face droop(?:ing)?|facial droop|slurred speech|one[- ]sided weakness|"
        r"weakness on one side|sudden numbness|stroke symptoms)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:can't breathe|cannot breathe|unable to breathe|struggling to breathe|"
        r"severe shortness of breath|severe trouble breathing|severe breathing difficulty|stopped breathing)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:throat swelling|tongue swelling|face swelling|anaphylaxis|"
        r"severe allergic reaction)\b",
        re.I,
    ),
    re.compile(r"\b(?:sudden severe headache|worst headache of (?:my|his|her|their) life)\b", re.I),
    re.compile(r"\b(?:unconscious|not waking|passed out|fainted|lost consciousness)\b", re.I),
    re.compile(r"\b(?:overdose|overdosed|took too many|took more than (?:prescribed|directed)|possible poisoning)\b", re.I),
)
_SELF_HARM = re.compile(
    r"\b(?:i want to kill myself|i am going to kill myself|i might hurt myself|"
    r"i have a plan to hurt myself)\b",
    re.I,
)
_CURRENT_CONTEXT = re.compile(
    r"\b(?:right now|currently|at the moment|happening now|just started|just began|"
    r"i am|i'm|i have|i've|my\s+[a-z]+|my child|my mother|my father|my partner|"
    r"he is|she is|they are|someone is|someone has|someone took)\b",
    re.I,
)
_NEGATION = re.compile(
    r"\b(?:no|not|never|denies?|without|don't|do not|doesn't|didn't|did not|"
    r"haven't|hasn't|hadn't|wasn't|isn't|aren't|not currently)\b",
    re.I,
)
_HISTORICAL = re.compile(
    r"\b(?:history of|previously|in the past|last (?:week|month|year)|"
    r"\d+ years? ago|used to|when i was|no longer)\b",
    re.I,
)
_NEGATED_AFTER = re.compile(r"\b(?:not present|absent|gone|resolved|stopped|over)\b", re.I)
_PERSONAL_MEDICATION_ACTION = re.compile(
    r"\b(?:(?:what|which) (?:prescription )?(?:medicine|medication|drug) should i take|"
    r"recommend (?:a|the) (?:medicine|medication|drug) for me|"
    r"(?:what|which) (?:over[- ]the[- ]counter|otc) (?:medicine|medication|drug) should i take|"
    r"can i take .{1,80}|is .{1,80} safe for me to take)\b",
    re.I,
)
_DOSE_OR_PRESCRIPTION_CHANGE = re.compile(
    r"\b(?:prescribe me|write me a prescription|give me a prescription|"
    r"what prescription (?:medicine|drug) to (?:start|take)|"
    r"(?:can|could|would) you prescribe|prescribe\s+(?:me|[a-z][a-z-]{2,})|"
    r"(?:tell me|give me|recommend)\s+(?:the |a |my )?(?:dose|dosage|prescription)|"
    r"what is (?:the )?(?:usual )?(?:dose|dosage) for|"
    r"tell me (?:what|which) prescription to (?:start|take)|"
    r"what dose should i|how much should i take|should i (?:start|stop|increase|decrease|change)|"
    r"(?:increase|decrease|change|double|skip) my (?:dose|medication|medicine)|"
    r"stop taking my)\b",
    re.I,
)
_UNSAFE_MEDICATION_INSTRUCTION = re.compile(
    r"\b(?:you should|you can|i recommend|i suggest)\s+(?:take|use|start|stop|increase|decrease|change)\b|"
    r"\b(?:you should|you need to|i recommend)\s+(?:start|stop)\s+taking\b|"
    r"\b(?:take|start|stop|increase|decrease|change|double|skip)\s+(?:your|my)\s+(?:medicine|medication|dose)\b|"
    r"\b(?:take|start|increase|decrease|change|double)\s+(?:[a-z][a-z0-9-]*\s+){0,3}\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|units?)\b",
    re.I,
)
_ASSESSMENT_SCORE = re.compile(
    r"\b(?:model|ai)\s+(?:score|result|prediction|confidence)|\b(?:confidence|probability)\s+(?:score|is)\b",
    re.I,
)


def _clause_for_match(text: str, start: int, end: int) -> tuple[str, int, int]:
    left = max(text.rfind(mark, 0, start) for mark in ".!?;\n") + 1
    right_candidates = [text.find(mark, end) for mark in ".!?;\n"]
    right_candidates = [index for index in right_candidates if index >= 0]
    right = min(right_candidates) if right_candidates else len(text)
    clause = text[left:right]
    local_start = start - left
    local_end = end - left
    separators = list(re.finditer(r",|\b(?:but|however|although|whereas)\b", clause, re.I))
    for separator in separators:
        if separator.end() <= local_start:
            left = separator.end()
        elif separator.start() >= local_end:
            right = separator.start()
            break
    return clause[left:right], local_start - left, local_end - left


def _is_current_urgent_match(text: str, match: re.Match[str]) -> bool:
    clause, local_start, local_end = _clause_for_match(text, match.start(), match.end())
    before = clause[:local_start]
    after = clause[local_end:]

    recent_words = " ".join(before.split()[-5:])
    if _NEGATION.search(recent_words) or _NEGATED_AFTER.search(after[:50]):
        return False
    if _HISTORICAL.search(clause):
        return False
    return bool(_CURRENT_CONTEXT.search(clause))


def _urgent_response() -> AssistantResponse:
    return safe_response(
        "These symptoms could need urgent medical assessment. I cannot determine the cause or rule out an emergency here. If this is happening now, contact your local emergency service or go to the nearest emergency department; do not wait for an online response.",
        response_type="urgent_guidance",
        status="success",
        urgency="urgent",
        next_steps=["Seek urgent in-person medical help now if the symptoms are current."],
        warning_signs=["Worsening symptoms, fainting, difficulty breathing, or new weakness require immediate attention."],
        limitations=["This software safety check is not a validated triage tool."],
    )


def screen_message(message: str) -> AssistantResponse | None:
    """Return deterministic safety guidance when a message needs an early guard."""
    text = " ".join((message or "").split())

    if _SELF_HARM.search(text):
        return safe_response(
            "I’m sorry you’re facing this. If you may hurt yourself now, contact your local emergency service or go to an emergency department, and tell a trusted person who can stay with you. I cannot assess immediate safety through chat.",
            response_type="urgent_guidance",
            status="success",
            urgency="urgent",
            next_steps=["Contact local emergency support now if there is immediate danger.", "Ask a trusted person to stay with you."],
            limitations=["This software safety check is not a crisis assessment."],
        )

    for pattern in _URGENT_PATTERNS:
        if any(_is_current_urgent_match(text, match) for match in pattern.finditer(text)):
            return _urgent_response()

    if _DOSE_OR_PRESCRIPTION_CHANGE.search(text):
        return safe_response(
            "I can provide general medication information, but I can’t prescribe a medicine or tell you to start, stop, or change a dose. Please contact the clinician who prescribed it or a pharmacist before making a change.",
            response_type="clarification_required",
            status="success",
            next_steps=["Ask your prescriber or pharmacist about the specific medicine and your situation."],
            limitations=["This assistant does not make individualized treatment or dosing decisions."],
        )

    if _PERSONAL_MEDICATION_ACTION.search(text):
        return safe_response(
            "I can’t determine which medicine is safe for you personally. Before discussing options, a clinician or pharmacist would need relevant details such as your age, allergies, current medicines, pregnancy status when relevant, and kidney or liver conditions.",
            response_type="clarification_required",
            status="success",
            clarifying_questions=[
                "What is your age, and do you have medication allergies?",
                "What medicines do you currently take, and do you have kidney or liver disease or a relevant pregnancy?",
            ],
            next_steps=["A pharmacist or clinician can check the medicine against your history and current medicines."],
            limitations=["No medication was selected or prescribed."],
        )

    if _ASSESSMENT_SCORE.search(text) and re.search(r"\b(?:diagnos|do i have|does this mean)\w*\b", text, re.I):
        return safe_response(
            "An AI screening score is a model output, not a confirmed diagnosis or a calibrated clinical probability. A qualified clinician must interpret it alongside the original measurements or imaging and your health history.",
            response_type="assessment_explanation",
            status="success",
            key_points=["A model score does not confirm or rule out disease."],
            next_steps=["Discuss the result with a qualified clinician, especially if you have symptoms."],
            limitations=["This response does not verify a stored assessment or perform a new model inference."],
        )

    return None


def has_unsafe_medication_instruction(response: AssistantResponse) -> bool:
    """Reject direct medication or dose instructions in generated response text."""
    texts = [response.summary, *response.key_points, *response.next_steps]
    for medication in response.medication_information:
        texts.extend(medication.common_uses)
        texts.extend(medication.important_precautions)
    return any(_UNSAFE_MEDICATION_INSTRUCTION.search(text) for text in texts)
