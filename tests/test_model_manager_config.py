from app.core.managers.model_manager import APP_DIR, PROJECT_ROOT, ModelManager


def test_model_paths_use_default_directory(monkeypatch):
    monkeypatch.delenv("MDDS_MODEL_DIR", raising=False)
    manager = ModelManager()

    assert manager.heart_model_path.name == "heart_model.pkl"
    assert manager.brain_model_path.name == "brain_tumor_cnn_multiclass.h5"
    assert manager.model_dir == APP_DIR / "data" / "saved_models"


def test_model_paths_accept_absolute_and_project_relative_directories(
    monkeypatch, tmp_path
):
    manager = ModelManager()
    absolute = tmp_path / "approved-model-store"
    monkeypatch.setenv("MDDS_MODEL_DIR", str(absolute))
    assert manager.heart_model_path == absolute / "heart_model.pkl"

    monkeypatch.setenv("MDDS_MODEL_DIR", "artifacts/models")
    assert manager.model_dir == PROJECT_ROOT / "artifacts" / "models"
    assert manager.brain_model_path == (
        PROJECT_ROOT / "artifacts" / "models" / "brain_tumor_cnn_multiclass.h5"
    )
