import pytest


@pytest.fixture
def app(tmp_path, monkeypatch):
    import app as app_module
    from app import create_app

    monkeypatch.setattr(app_module, "PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-session-secret",
            "DATABASE_PATH": tmp_path / "test.db",
            "INSTANCE_PATH": tmp_path / "instance",
            "WTF_CSRF_ENABLED": False,
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()
