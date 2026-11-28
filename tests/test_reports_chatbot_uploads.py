from io import BytesIO
from types import SimpleNamespace

from PIL import Image
import pytest

from app.core.managers.database_manager import db_manager
from app.services.authentication.auth_service import auth_service
from app.services.chatbot.chatbot_service import ChatbotService
from app.services.user_settings.user_settings_service import user_settings_service


def create_account(username, email):
    success, message = auth_service.register(username, email, "test-password")
    assert success, message
    return auth_service.login(email, "test-password")[1]


def login(client, email):
    response = client.post(
        "/login", data={"identifier": email, "password": "test-password"}
    )
    assert response.status_code == 302


def test_report_pdf_is_generated_and_owned_by_requesting_user(client):
    user = create_account("alice", "alice@example.test")
    log_id = db_manager.execute_and_get_id(
        """
        INSERT INTO prediction_logs
        (user_id, model_type, input_summary, prediction_result, probability, created_at)
        VALUES (?, 'heart_disease', 'synthetic test input', 'Medium', 0.53, '2026-01-01T00:00:00+00:00')
        """,
        (user.id,),
    )

    login(client, "alice@example.test")
    report = client.get(f"/reports/heart/{log_id}")
    assert report.status_code == 200
    assert report.mimetype == "application/pdf"
    assert report.data.startswith(b"%PDF-")

    second_client = client.application.test_client()
    other_user = create_account("bob", "bob@example.test")
    assert other_user.id != user.id
    login(second_client, "bob@example.test")
    assert second_client.get(f"/reports/heart/{log_id}").status_code == 302


def test_account_deletion_removes_owned_rows_in_one_transaction(client):
    user = create_account("delete-me", "delete-me@example.test")
    db_manager.execute(
        "INSERT INTO prediction_logs "
        "(user_id, model_type, prediction_result, created_at) VALUES (?, 'heart_disease', 'Low', '2026-01-01')",
        (user.id,),
    )
    db_manager.execute(
        "INSERT INTO chat_logs (user_id, role, message, created_at) "
        "VALUES (?, 'user', 'synthetic message', '2026-01-01')",
        (user.id,),
    )

    success, _message = user_settings_service.delete_account(user.id)
    assert success
    assert db_manager.fetch_one("SELECT id FROM users WHERE id = ?", (user.id,)) is None
    assert db_manager.fetch_one(
        "SELECT id FROM prediction_logs WHERE user_id = ?", (user.id,)
    ) is None
    assert db_manager.fetch_one(
        "SELECT id FROM chat_logs WHERE user_id = ?", (user.id,)
    ) is None


def test_chatbot_missing_key_and_safe_prompt(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    service = ChatbotService()
    try:
        service._get_client()
        assert False, "Expected a clear unavailable error without a key."
    except RuntimeError as error:
        assert "GROQ_API_KEY" in str(error)

    prompt = service._build_system_prompt().lower()
    assert "cannot diagnose" in prompt
    assert "cannot" in prompt and "prescribe" in prompt
    assert "perfect machine-learning estimates" not in prompt


def test_chatbot_sends_only_the_current_message(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-provider-key")

    class FakeCompletions:
        messages = None

        def create(self, **kwargs):
            self.messages = kwargs["messages"]
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="General information."))]
            )

    completions = FakeCompletions()
    service = ChatbotService()
    service._client = SimpleNamespace(
        chat=SimpleNamespace(completions=completions)
    )
    monkeypatch.setattr(
        service,
        "_build_user_medical_context",
        lambda _user_id: pytest.fail("Stored history must not be sent automatically."),
    )
    reply = service.send_message(123, "I have chest pain and feel unwell.")

    assert reply == "General information."
    assert len(completions.messages) == 2
    assert "heart_disease" not in str(completions.messages).lower()


def test_brain_upload_is_private_and_bound_to_session(client, tmp_path, monkeypatch):
    import app.routes as routes
    from app.services.prediction.prediction_service import prediction_service

    monkeypatch.setattr(routes, "BRAIN_UPLOAD_DIR", tmp_path / "private-uploads")
    monkeypatch.setattr(
        prediction_service,
        "predict_brain_tumor",
        lambda image_path, user_id: {
            "predicted_class": "no_tumor",
            "probability": 0.9,
            "probabilities": {"no_tumor": 0.9},
            "is_tumor": False,
            "suggestion": "Synthetic smoke result.",
            "log_id": None,
        },
    )
    create_account("alice", "alice@example.test")
    login(client, "alice@example.test")

    image_bytes = BytesIO()
    Image.new("RGB", (12, 12), color=(20, 30, 40)).save(image_bytes, format="PNG")
    image_bytes.seek(0)
    response = client.post(
        "/brain-tumor",
        data={"mri_image": (image_bytes, "patient.png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200

    with client.session_transaction() as session:
        filename = session["brain_upload"]["filename"]
        assert filename != "patient.png"

    private_image = client.get(f"/brain-image/{filename}")
    assert private_image.status_code == 200
    assert private_image.mimetype == "image/png"
    private_image.close()
    assert client.get(f"/static/uploads/brain/{filename}").status_code == 404
    stored_path = tmp_path / "private-uploads" / filename
    assert stored_path.is_file()

    other_client = client.application.test_client()
    create_account("bob", "bob@example.test")
    login(other_client, "bob@example.test")
    assert other_client.get(f"/brain-image/{filename}").status_code == 404

    assert client.post("/logout").status_code == 302
    assert not stored_path.exists()
