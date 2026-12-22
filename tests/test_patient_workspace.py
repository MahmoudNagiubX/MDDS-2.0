import sqlite3

import pytest

from app.core.managers.database_manager import DatabaseManager, db_manager
from app.services.authentication.auth_service import auth_service
from app.services.patient_workspace_service import PatientWorkspaceService


def _register(username):
    ok, message = auth_service.register(username, f"{username}@example.test", "password123")
    assert ok, message
    row = db_manager.fetch_one("SELECT id FROM users WHERE username = ?", (username,))
    return int(row["id"])


def test_profile_is_owned_optional_and_consent_defaults_off(app):
    user_id = _register("profile-user")
    other_id = _register("profile-other")
    service = PatientWorkspaceService()
    profile = service.get_profile(user_id)
    assert profile["assistant_context_consent"] is False
    profile = service.update_profile(user_id, {
        "date_of_birth": "1990-04-02",
        "known_allergies": ["Example allergy"],
        "assistant_context_consent": True,
    })
    assert profile["assistant_context_consent"] is True
    context = service.assistant_context(user_id)
    assert context["status"] == "available"
    assert "date_of_birth" not in context["context"]
    assert context["context"]["age_years"] >= 35
    assert service.get_profile(other_id)["known_allergies"] == []


def test_profile_rejects_unknown_fields_and_invalid_consent(app):
    user_id = _register("profile-validation")
    service = PatientWorkspaceService()
    with pytest.raises(ValueError, match="Unsupported"):
        service.update_profile(user_id, {"patient_id": 100})
    with pytest.raises(ValueError, match="boolean"):
        service.update_profile(user_id, {"assistant_context_consent": "yes"})


def test_disabling_saved_context_consent_clears_persisted_chat_history(app):
    user_id = _register("profile-consent-revocation")
    service = PatientWorkspaceService()
    service.update_profile(user_id, {"assistant_context_consent": True})
    db_manager.execute(
        "INSERT INTO chat_logs (user_id, role, message, created_at) VALUES (?, 'user', ?, '2026-12-01T10:00:00+00:00')",
        (user_id, "A saved health question"),
    )
    assert db_manager.fetch_one("SELECT id FROM chat_logs WHERE user_id = ?", (user_id,)) is not None

    service.update_profile(user_id, {"assistant_context_consent": False})

    assert db_manager.fetch_one("SELECT id FROM chat_logs WHERE user_id = ?", (user_id,)) is None


def test_clearing_saved_profile_also_clears_chat_history(app):
    user_id = _register("profile-clear-context")
    service = PatientWorkspaceService()
    service.update_profile(user_id, {"assistant_context_consent": True})
    db_manager.execute(
        "INSERT INTO chat_logs (user_id, role, message, created_at) VALUES (?, 'user', ?, '2026-12-01T10:00:00+00:00')",
        (user_id, "A saved health question"),
    )

    assert service.clear_profile(user_id) is True

    assert db_manager.fetch_one("SELECT id FROM chat_logs WHERE user_id = ?", (user_id,)) is None


def test_assessments_are_user_scoped_filterable_and_deletable(app):
    user_id = _register("assessment-owner")
    other_id = _register("assessment-other")
    service = PatientWorkspaceService()
    result = {
        "id": "11111111-1111-4111-8111-111111111111",
        "module": "cardiovascular",
        "created_at": "2026-11-29T00:00:00+00:00",
        "model": {"id": "cardiovascular_catboost", "version": "run-1"},
        "inputs": {"age_years": 50},
        "result": {"classification": "screen_negative", "model_score": 0.2},
        "explanation": {},
        "limitations": ["Not a diagnosis"],
    }
    stored = service.create_assessment(user_id, result)
    assert stored["id"] == result["id"]
    assert service.get_assessment(other_id, result["id"]) is None
    assert service.list_assessments(user_id, module="cardiovascular")["total"] == 1
    dashboard = service.dashboard(user_id)
    assert dashboard["assessment_count"] == 1
    assert dashboard["recent_assessments"][0]["result"]["patient_interpretation"]["state"] == "no_pattern_detected"
    assert service.delete_assessment(other_id, result["id"]) is False
    assert service.delete_assessment(user_id, result["id"]) is True
    assert service.get_assessment(user_id, result["id"]) is None


def test_additive_schema_initialization_preserves_existing_rows(tmp_path):
    db_path = tmp_path / "legacy.sqlite"
    connection = sqlite3.connect(db_path)
    connection.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT, is_active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE prediction_logs (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, model_type TEXT NOT NULL,
            input_summary TEXT, prediction_result TEXT NOT NULL, probability REAL, created_at TEXT NOT NULL);
        CREATE TABLE chat_logs (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, role TEXT NOT NULL,
            message TEXT NOT NULL, created_at TEXT NOT NULL);
        INSERT INTO users VALUES (1, 'existing', 'existing@example.test', 'hash', '2026-01-01', NULL, 1);
        INSERT INTO prediction_logs VALUES (1, 1, 'legacy', 'redacted', 'old-result', 0.4, '2026-01-01');
    """)
    connection.commit()
    connection.close()

    manager = DatabaseManager(db_path)
    manager.init_db()
    assert manager.fetch_one("SELECT username FROM users WHERE id = 1")["username"] == "existing"
    assert manager.fetch_one("SELECT prediction_result FROM prediction_logs WHERE id = 1")["prediction_result"] == "old-result"
    assert manager.fetch_one("SELECT name FROM sqlite_master WHERE type='table' AND name='assessments'") is not None
    assert manager.fetch_one("PRAGMA integrity_check")[0] == "ok"


def test_schema_initialization_rolls_back_partial_changes_on_malformed_existing_table(tmp_path):
    db_path = tmp_path / "malformed.sqlite"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE assessments (assessment_id TEXT PRIMARY KEY)")
    connection.commit()
    connection.close()

    manager = DatabaseManager(db_path)
    with pytest.raises(sqlite3.OperationalError, match="no such column: user_id"):
        manager.init_db()

    tables = {
        row["name"]
        for row in manager.fetch_all("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    }
    assert tables == {"assessments"}
    assert manager.fetch_one("PRAGMA integrity_check")[0] == "ok"
