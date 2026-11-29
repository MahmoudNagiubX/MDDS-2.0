from __future__ import annotations

import json
from importlib import import_module

import pytest

from app.core.managers.database_manager import db_manager
from app.services.authentication.auth_service import auth_service


routes = import_module("app.routes")


HEART_FORM = {
    "age_years": "50",
    "gender": "1",
    "height": "170",
    "weight": "70",
    "ap_hi": "130",
    "ap_lo": "80",
    "cholesterol": "2",
    "gluc": "1",
    "smoke": "0",
    "alco": "0",
    "active": "1",
}


def test_legacy_heart_page_uses_selected_model_and_unified_assessment(client, monkeypatch):
    success, message = auth_service.register("heart-page-user", "heart-page@example.test", "test-password")
    assert success, message
    user = auth_service.login("heart-page@example.test", "test-password")[1]
    with client.session_transaction() as session:
        session["user_id"] = user.id
        session["username"] = user.username

    calls = []

    def selected_assessment(module, payload):
        calls.append((module, dict(payload)))
        return {
            "module": "cardiovascular",
            "model": {
                "id": "cardiovascular_catboost",
                "architecture": "CatBoostClassifier",
                "version": "synthetic-test-version",
                "artifact_sha256": "synthetic-test-hash",
            },
            "result": {
                "label": "Cardiovascular screening",
                "classification": "screen_positive",
                "model_score": 0.62,
                "decision_threshold": 0.3737,
                "calibrated": False,
            },
            "inputs": {"age_years": 50.0},
            "explanation": {"method": "CatBoost SHAP", "features": []},
            "limitations": ["Synthetic test result; not a diagnosis."],
            "next_steps": ["Discuss the result with a qualified clinician."],
        }

    monkeypatch.setattr(routes.selected_assessment_service, "assess_tabular", selected_assessment)
    monkeypatch.setattr(
        routes.prediction_service,
        "predict_heart_disease",
        lambda *_args: pytest.fail("The active page must not call the legacy Random Forest service."),
    )

    response = client.post("/heart-disease", data=HEART_FORM)

    assert response.status_code == 200
    assert calls == [("cardiovascular", HEART_FORM)]
    assert b"Screen positive" in response.data
    assert b"not a prospective risk estimate" in response.data
    assert b"Download Assessment Report" in response.data

    stored = db_manager.fetch_one(
        "SELECT module, model_id, result_json FROM assessments WHERE user_id = ?",
        (user.id,),
    )
    assert stored["module"] == "cardiovascular"
    assert stored["model_id"] == "cardiovascular_catboost"
    assert json.loads(stored["result_json"])["classification"] == "screen_positive"
    assert db_manager.fetch_one("SELECT COUNT(*) AS count FROM prediction_logs WHERE user_id = ?", (user.id,))["count"] == 0


def test_legacy_heart_form_uses_selected_training_fields(client):
    success, message = auth_service.register("heart-schema-user", "heart-schema@example.test", "test-password")
    assert success, message
    user = auth_service.login("heart-schema@example.test", "test-password")[1]
    with client.session_transaction() as session:
        session["user_id"] = user.id

    response = client.get("/heart-disease")

    assert response.status_code == 200
    for name in HEART_FORM:
        assert f'name="{name}"'.encode() in response.data
    for obsolete in ("cp", "trestbps", "thalach", "oldpeak", "thal"):
        assert f'name="{obsolete}"'.encode() not in response.data
