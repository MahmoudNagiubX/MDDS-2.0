import re

from app import create_app


def register(client, username="alice", email="alice@example.test"):
    return client.post(
        "/register",
        data={
            "username": username,
            "email": email,
            "password": "test-password",
            "confirm_password": "test-password",
        },
    )


def test_pages_health_and_readiness(client):
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/static/styles/main.css").status_code == 200
    assert client.get("/dashboard").status_code == 302

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json == {"status": "ok"}

    readiness = client.get("/api/ready")
    assert readiness.status_code == 503
    assert readiness.json["database"] == "ready"
    assert readiness.json["status"] == "degraded"
    assert "SECRET_KEY" not in readiness.text
    assert str(readiness.request.environ["PATH_INFO"]) not in readiness.text


def test_registration_login_logout_and_protected_routes(client):
    assert register(client).status_code == 302
    assert register(client).status_code == 302

    with client.session_transaction() as session:
        session["old_state"] = "must be cleared on login"

    response = client.post(
        "/login",
        data={"identifier": "ALICE@EXAMPLE.TEST", "password": "test-password"},
    )
    assert response.status_code == 302
    assert client.get("/dashboard").status_code == 200
    assert client.get("/settings").status_code == 200

    with client.session_transaction() as session:
        assert session["username"] == "alice"
        assert "old_state" not in session

    assert client.get("/logout").status_code == 405
    assert client.post("/logout").status_code == 302
    assert client.get("/dashboard").status_code == 302


def test_invalid_login_does_not_authenticate(client):
    register(client)
    response = client.post(
        "/login",
        data={"identifier": "alice", "password": "wrong-password"},
    )
    assert response.status_code == 302
    assert client.get("/dashboard").status_code == 302


def test_browser_post_forms_include_and_enforce_csrf(tmp_path, monkeypatch):
    import app as app_module

    monkeypatch.setattr(app_module, "PROJECT_ROOT", tmp_path)
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "csrf-test-secret",
            "DATABASE_PATH": tmp_path / "csrf.db",
            "WTF_CSRF_ENABLED": True,
        }
    )
    csrf_client = application.test_client()

    rejected = csrf_client.post(
        "/register",
        data={
            "username": "alice",
            "email": "alice@example.test",
            "password": "test-password",
            "confirm_password": "test-password",
        },
    )
    assert rejected.status_code == 400

    page = csrf_client.get("/register")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True))
    assert token is not None
    accepted = csrf_client.post(
        "/register",
        data={
            "csrf_token": token.group(1),
            "username": "alice",
            "email": "alice@example.test",
            "password": "test-password",
            "confirm_password": "test-password",
        },
    )
    assert accepted.status_code == 302
