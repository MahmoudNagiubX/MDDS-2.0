from app.services.patient_workspace_service import patient_workspace_service


def _api_register(client, username):
    response = client.post("/api/auth/register", json={
        "username": username,
        "email": f"{username}@example.test",
        "password": "safe-test-password",
    })
    assert response.status_code == 201
    return response.json["user"]


def _api_login(client, username):
    response = client.post("/api/auth/login", json={
        "identifier": f"{username}@example.test",
        "password": "safe-test-password",
    })
    assert response.status_code == 200
    return response


from importlib import import_module

from werkzeug.exceptions import RequestEntityTooLarge


main_routes = import_module("app.routes")


def test_json_auth_profile_dashboard_and_history_are_user_scoped(client, app):
    owner = _api_register(client, "api-owner")
    _api_login(client, "api-owner")
    assert client.get("/api/auth/me").json["user"]["id"] == owner["id"]
    assert client.get("/api/patient/profile").json["profile"]["assistant_context_consent"] is False
    patched = client.patch("/api/patient/profile", json={
        "known_allergies": ["synthetic example"],
        "assistant_context_consent": True,
    })
    assert patched.status_code == 200
    assert patched.json["profile"]["known_allergies"] == ["synthetic example"]

    patient_workspace_service.create_assessment(owner["id"], {
        "id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        "module": "diabetes",
        "model": {"id": "diabetes_catboost", "architecture": "CatBoostClassifier", "version": "test-run"},
        "result": {"classification": "screen_negative", "model_score": 0.1},
        "inputs": {"Age": 8},
        "explanation": {},
        "limitations": ["Synthetic test only"],
    })
    listed = client.get("/api/assessments?module=diabetes&page=1").json["assessments"]
    assert listed["total"] == 1
    assert listed["items"][0]["model"]["architecture"] == "CatBoostClassifier"
    assert client.get("/api/patient/dashboard").json["dashboard"]["assessment_count"] == 1
    assert client.get("/api/assessments/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/report").data.startswith(b"%PDF-")

    _api_register(client, "api-other")
    _api_login(client, "api-other")
    assert client.get("/api/assessments/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa").status_code == 404
    assert client.delete("/api/assessments/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa").status_code == 404
    assert client.get("/api/patient/profile").json["profile"]["known_allergies"] == []


def test_json_auth_rejects_duplicate_and_bad_credentials(client):
    _api_register(client, "api-duplicate")
    duplicate = client.post("/api/auth/register", json={
        "username": "api-duplicate", "email": "api-duplicate@example.test", "password": "safe-test-password",
    })
    assert duplicate.status_code == 409
    assert client.post("/api/auth/login", json={"identifier": "absent", "password": "bad"}).status_code == 401


def test_assessment_schema_and_readiness_are_truthful(client, monkeypatch):
    schema = client.get("/api/assessment-schemas")
    assert schema.status_code == 200
    assert schema.json["schemas"]["brain"]["maximum_bytes"] == 7 * 1024 * 1024
    assert schema.json["schemas"]["brain"]["class_mapping"] == {
        "0": "glioma", "1": "meningioma", "2": "no_tumor", "3": "pituitary",
    }
    assert schema.json["schemas"]["brain"]["preprocessing"]["segmentation"]["threshold"] == 0.3
    assert schema.json["schemas"]["cardiovascular"]["derived_constraints"]["bmi"] == {
        "minimum": 12, "maximum": 80, "unit": "kg/m^2",
    }
    heart_fields = {field["name"]: field for field in schema.json["schemas"]["cardiovascular"]["fields"]}
    assert heart_fields["ap_hi"]["constraints"]["minimum"] == 50
    diabetes_fields = {field["name"]: field for field in schema.json["schemas"]["diabetes"]["fields"]}
    assert diabetes_fields["Age"]["constraints"]["meaning"] == "ordered age band, not age in years"
    assert diabetes_fields["BMI"]["constraints"] == {"minimum": 12, "maximum": 98, "integer": True}
    kidney_fields = {field["name"]: field for field in schema.json["schemas"]["kidney"]["fields"]}
    assert kidney_fields["sc"]["constraints"] == {
        "minimum": 0.1, "maximum": 100, "unit": "not specified by verified source",
    }
    assert schema.json["schemas"]["kidney"]["completeness_policy"]["minimum_observed_features"] == 12
    readiness = client.get("/api/ready")
    assert readiness.status_code == 503
    assert readiness.json["models"]["brain_unet_resnet34"] in {"missing", "dependency_unavailable", "not_loaded"}
    assert readiness.json["medical_assistant"] in {"unavailable", "configured_unverified"}

    monkeypatch.setenv("GROQ_API_KEY", "configured-presence-only-token")
    configured_readiness = client.get("/api/ready")
    assert configured_readiness.status_code == 503
    assert configured_readiness.json["medical_assistant"] == "configured_unverified"
    assert configured_readiness.json["medical_assistant_live_verified"] is False

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    unconfigured_readiness = client.get("/api/ready")
    assert unconfigured_readiness.status_code == 503
    assert unconfigured_readiness.json["medical_assistant"] == "unavailable"


def test_csrf_is_required_for_mutating_json_routes(tmp_path):
    from app import create_app

    csrf_app = create_app({
        "TESTING": True,
        "SECRET_KEY": "csrf-test-secret",
        "DATABASE_PATH": tmp_path / "csrf-test.db",
        "INSTANCE_PATH": tmp_path / "csrf-instance",
        "WTF_CSRF_ENABLED": True,
        "WTF_CSRF_CHECK_DEFAULT": True,
    })
    client = csrf_app.test_client()
    token = client.get("/api/auth/csrf-token").json["csrf_token"]
    registered = client.post("/api/auth/register", json={
        "username": "csrf-user", "email": "csrf-user@example.test", "password": "safe-test-password",
    }, headers={"X-CSRFToken": token})
    assert registered.status_code == 201
    logged_in = client.post("/api/auth/login", json={
        "identifier": "csrf-user@example.test", "password": "safe-test-password",
    }, headers={"X-CSRFToken": token})
    assert logged_in.status_code == 200
    token = client.get("/api/auth/csrf-token").json["csrf_token"]
    assert client.patch("/api/patient/profile", json={"weight_kg": 70}).status_code == 400
    response = client.patch("/api/patient/profile", json={"weight_kg": 70}, headers={"X-CSRFToken": token})
    assert response.status_code == 200
    assert response.json["profile"]["weight_kg"] == 70


def test_api_payload_limit_errors_use_the_standard_error_contract(app):
    with app.test_request_context("/api/assessments/brain", method="POST"):
        response, status = main_routes.request_too_large(RequestEntityTooLarge())

    assert status == 413
    assert response.get_json()["error"] == {
        "code": "payload_too_large",
        "message": "The request exceeds the 8 MB upload limit.",
    }
