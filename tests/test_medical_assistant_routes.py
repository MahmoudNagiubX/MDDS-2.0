from __future__ import annotations

from app.services.authentication.auth_service import auth_service
from app.services.chatbot.response_schema import AssistantSource, safe_response


def create_user():
    success, message = auth_service.register("assistant-route-user", "assistant-route@example.test", "test-password")
    assert success, message
    return auth_service.login("assistant-route@example.test", "test-password")[1]


def authenticate(client):
    user = create_user()
    with client.session_transaction() as session:
        session["user_id"] = user.id
    return user


def test_chat_endpoint_requires_authenticated_active_session(client):
    response = client.post("/api/assistant/chat", json={"message": "Explain blood pressure."})

    assert response.status_code == 401
    assert response.get_json()["error"] == {
        "code": "unauthorized",
        "message": "Authentication required.",
    }


def test_chat_endpoint_requires_json_and_rejects_client_patient_identity(client):
    authenticate(client)
    unsupported = client.post("/api/assistant/chat", data="hello")
    assert unsupported.status_code == 415
    assert unsupported.get_json()["error"]["code"] == "unsupported_media_type"

    response = client.post(
        "/api/assistant/chat",
        json={"message": "Explain blood pressure.", "user_id": 999, "use_patient_context": True},
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"


def test_chat_endpoint_uses_only_session_user_and_returns_structured_contract(client, monkeypatch):
    user = authenticate(client)
    calls = []

    def respond(
        user_id,
        message,
        *,
        use_patient_context=False,
        assessment_id=None,
        conversation_history=None,
    ):
        calls.append((user_id, message, use_patient_context, assessment_id, conversation_history))
        return safe_response(
            "Please share what you would like to know.",
            response_type="clarification_required",
            status="success",
            clarifying_questions=["What is your main concern?"],
        )

    monkeypatch.setattr("app.routes.medical_agent.respond", respond)
    response = client.post(
        "/api/assistant/chat",
        json={
            "message": "Help me understand this symptom.",
            "use_patient_context": True,
            "assessment_id": "c9fd7ae2-d20d-4bee-92db-88dcd5a4150a",
            "conversation_history": [
                {"role": "user", "content": "I had a kidney screening."},
                {"role": "assistant", "content": "I can explain a saved result."},
            ],
        },
    )

    assert response.status_code == 200
    assert calls == [(
        user.id,
        "Help me understand this symptom.",
        True,
        "c9fd7ae2-d20d-4bee-92db-88dcd5a4150a",
        [
            {"role": "user", "content": "I had a kidney screening."},
            {"role": "assistant", "content": "I can explain a saved result."},
        ],
    )]
    assert response.get_json()["response_type"] == "clarification_required"
    assert response.get_json()["clarifying_questions"]
    assert "sources" in response.get_json()
    assert "tools_used" in response.get_json()


def test_inactive_or_deleted_session_user_is_rejected(client):
    with client.session_transaction() as session:
        session["user_id"] = 99999

    response = client.post("/api/assistant/chat", json={"message": "Explain blood pressure."})

    assert response.status_code == 401


def test_chat_endpoint_starts_without_groq_configuration_and_returns_503(client, monkeypatch):
    authenticate(client)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    response = client.post("/api/assistant/chat", json={"message": "Explain blood pressure."})

    assert response.status_code == 503
    assert response.get_json()["status"] == "service_unavailable"
    assert "sources" in response.get_json()


def test_provider_unavailable_and_rate_limit_have_appropriate_http_statuses(client, monkeypatch):
    authenticate(client)
    monkeypatch.setattr(
        "app.routes.medical_agent.respond",
        lambda *_args, **_kwargs: safe_response(
            "Unavailable.", status="service_unavailable", limitations=["provider unavailable"]
        ),
    )
    assert client.post("/api/assistant/chat", json={"message": "Explain blood pressure."}).status_code == 503

    monkeypatch.setattr(
        "app.routes.medical_agent.respond",
        lambda *_args, **_kwargs: safe_response(
            "Rate limited.", status="service_unavailable", limitations=["model provider returned a rate-limit response"]
        ),
    )
    assert client.post("/api/assistant/chat", json={"message": "Explain blood pressure."}).status_code == 429


def test_existing_chatbot_page_renders_structured_answer_and_keeps_context_off_by_default(client, monkeypatch):
    authenticate(client)
    calls = []
    response_object = safe_response(
        "Blood pressure is a health measurement.",
        response_type="medical_information",
        status="success",
    ).model_copy(
        update={
            "key_points": ["Discuss repeated high readings with a clinician."],
            "sources": [
                AssistantSource(
                    id="source-1",
                    title="High blood pressure",
                    url="https://medlineplus.gov/highbloodpressure.html",
                    provider="MedlinePlus",
                    retrieved_at="2026-01-01T00:00:00+00:00",
                )
            ],
        }
    )
    monkeypatch.setattr(
        "app.routes.medical_agent.respond",
        lambda user_id, message, *, use_patient_context=False: calls.append(
            (user_id, message, use_patient_context)
        )
        or response_object,
    )

    response = client.post("/chatbot", data={"message": "Explain blood pressure."})

    assert response.status_code == 200
    assert calls[0][2] is False
    assert b"Key points" in response.data
    assert b"High blood pressure (MedlinePlus)" in response.data
    assert b'rel="noopener noreferrer"' in response.data


def test_csrf_token_endpoint_supports_authenticated_same_origin_api_post(tmp_path, monkeypatch):
    from app import create_app

    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "csrf-test-secret",
            "DATABASE_PATH": tmp_path / "csrf-assistant.db",
            "WTF_CSRF_ENABLED": True,
        }
    )
    client = app.test_client()
    authenticate(client)
    monkeypatch.setattr(
        "app.routes.medical_agent.respond",
        lambda *_args, **_kwargs: safe_response(
            "Please describe the health question.",
            response_type="clarification_required",
            status="success",
        ),
    )

    token_response = client.get("/api/assistant/csrf-token")
    assert token_response.status_code == 200
    token = token_response.get_json()["csrf_token"]
    rejected = client.post("/api/assistant/chat", json={"message": "Explain blood pressure."})
    accepted = client.post(
        "/api/assistant/chat",
        json={"message": "Explain blood pressure."},
        headers={"X-CSRFToken": token},
    )

    assert rejected.status_code == 400
    assert accepted.status_code == 200
