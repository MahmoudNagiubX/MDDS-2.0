"""Bounded symptom questions using only the recent consented chat."""

import re

from app.services.chatbot.response_schema import safe_response


_SYMPTOM = re.compile(
    r"\b(?:headaches?|fever|cough|(?:stomach|abdominal) pain|dizz\w*|tired|weak|"
    r"nause\w*|sore throat|high blood pressure|blood pressure is high)\b", re.I,
)
_ILL = re.compile(r"\b(?:ill|sick|unwell|not feeling well)\b", re.I)
_PERSONAL = re.compile(r"\b(?:i (?:feel|have|am|keep|got|(?:have )?been)|i['’]m|my)\b", re.I)
_ARABIC_SYMPTOM = re.compile(r"(?:صداع|حرارة|حمى|كحة|سعال|مغص|دوخة|غثيان|تعبان|مريض|أشعر بألم)")
_DURATION = re.compile(
    r"^(?:since\b|for\b|about\b|yesterday\b|today\b|last\b|this morning\b|"
    r"(?:\d+|one|two|three|a few) (?:minutes?|hours?|days?|weeks?)\b|منذ|من إمبارح|من امبارح)",
    re.I,
)
_QUESTIONS = {
    "en": ("How long have you had this symptom?", "How much is it affecting what you can do today?"),
    "ar": ("منذ متى بدأت هذه الأعراض؟", "إلى أي مدى تؤثر الأعراض على نشاطك اليوم؟"),
}


def symptom_intake(message, history):
    text = " ".join(message.split())
    arabic = bool(re.search(r"[\u0600-\u06ff]", text))
    language = "ar" if arabic else "en"
    duration, impact = _QUESTIONS[language]
    if history and history[-1]["role"] == "assistant" and duration in history[-1]["content"] and _DURATION.search(text):
        summary = "شكرًا لتوضيح وقت بداية الأعراض." if arabic else "Thanks for clarifying when it started."
        question = impact
    elif history and history[-1]["role"] == "assistant" and impact in history[-1]["content"] and re.fullmatch(
        r"(?:mild|moderate|severe|a little|a lot|not much|very much|خفيف|متوسط|شديد)[.! ]*", text, re.I
    ):
        return safe_response(
            "إذا استمرت الأعراض أو ساءت، تواصل مع مختص صحي."
            if arabic else "If the symptom persists or gets worse, contact a healthcare professional.",
            response_type="medical_information", status="success",
        )
    elif _ARABIC_SYMPTOM.search(text) or (_PERSONAL.search(text) and _SYMPTOM.search(text)):
        if "?" in text or "؟" in text:
            return None
        summary = "أفهم أنك لا تشعر بأنك بخير." if arabic else "I’m sorry you’re feeling unwell."
        question = duration
        if re.search(r"\bblood pressure\b", text, re.I):
            question = "What were the two numbers on your most recent blood pressure reading?"
    elif _PERSONAL.search(text) and _ILL.search(text) and "?" not in text:
        summary = "I’m sorry you’re feeling unwell."
        question = "What symptom is bothering you most right now?"
    else:
        return None
    return safe_response(
        summary, response_type="clarification_required", status="success", clarifying_questions=[question],
    )
