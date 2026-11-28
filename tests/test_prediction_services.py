from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from app.models.brain.brain_tumor_model import BrainTumorModel
from app.models.heart.heart_disease_model import HeartDiseaseModel
from app.services.prediction.prediction_service import PredictionService


VALID_HEART_INPUT = {
    "age": "55",
    "sex": "1",
    "cp": "0",
    "trestbps": "140",
    "chol": "240",
    "fbs": "0",
    "restecg": "1",
    "thalach": "150",
    "exang": "0",
    "oldpeak": "1.2",
    "slope": "1",
    "ca": "4",
    "thal": "0",
}


class FakeHeartModel:
    def __init__(self):
        self.received = None

    def predict(self, features):
        self.received = features
        return "Medium", 0.53


def test_heart_input_is_validated_and_passed_in_training_order(monkeypatch):
    from app.core.managers.model_manager import model_manager

    fake_model = FakeHeartModel()
    monkeypatch.setattr(model_manager, "get_heart_model", lambda: fake_model)
    result = PredictionService().predict_heart_disease(VALID_HEART_INPUT, None)

    assert result["risk_label"] == "Medium"
    assert result["probability"] == 0.53
    assert list(fake_model.received) == [
        "age", "sex", "cp", "trestbps", "chol", "fbs", "restecg",
        "thalach", "exang", "oldpeak", "slope", "ca", "thal",
    ]
    assert fake_model.received["ca"] == 4


def test_heart_prediction_is_persisted_for_its_requesting_user(monkeypatch):
    from app.core.managers.database_manager import db_manager
    from app.core.managers.model_manager import model_manager
    from app.services.authentication.auth_service import auth_service

    ok, message = auth_service.register("screening-user", "screening@example.test", "test-password")
    assert ok, message
    user = auth_service.login("screening@example.test", "test-password")[1]
    monkeypatch.setattr(model_manager, "get_heart_model", lambda: FakeHeartModel())

    result = PredictionService().predict_heart_disease(VALID_HEART_INPUT, user.id)
    row = db_manager.fetch_one(
        "SELECT user_id, model_type, prediction_result FROM prediction_logs WHERE id = ?",
        (result["log_id"],),
    )
    assert row["user_id"] == user.id
    assert row["model_type"] == "heart_disease"
    assert row["prediction_result"] == "Medium"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("age", ""),
        ("chol", "not-a-number"),
        ("age", "nan"),
        ("cp", "4"),
        ("ca", "5"),
        ("sex", "0.5"),
    ],
)
def test_invalid_heart_inputs_are_rejected(field, value):
    from app.core.managers.model_manager import model_manager

    service = PredictionService()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(model_manager, "get_heart_model", lambda: FakeHeartModel())
    try:
        invalid = dict(VALID_HEART_INPUT)
        invalid[field] = value
        with pytest.raises(ValueError):
            service.predict_heart_disease(invalid, None)
    finally:
        monkeypatch.undo()


def test_heart_model_uses_saved_feature_order():
    class Model:
        classes_ = np.array([0, 1])

        def predict_proba(self, values):
            self.values = values
            return np.array([[0.2, 0.8]])

    fake = Model()
    model = HeartDiseaseModel()
    model.loaded_model = fake
    model.feature_names = ["chol", "age"]
    label, probability = model.predict({"age": 55, "chol": 240})
    assert label == "High"
    assert probability == 0.8
    assert fake.values.to_numpy().tolist() == [[240.0, 55.0]]
    with pytest.raises(ValueError, match="Missing required"):
        model.predict({"age": 55})


def create_test_png(path):
    Image.new("RGB", (32, 24), color=(64, 120, 200)).save(path, format="PNG")


def test_brain_preprocessing_shape_rgb_and_pixel_range(tmp_path):
    path = tmp_path / "synthetic.png"
    create_test_png(path)
    model = BrainTumorModel(model_path=tmp_path / "not-loaded.h5")
    batch = model._preprocess_image(path)
    assert batch.shape == (1, 128, 128, 3)
    assert batch.dtype == np.float32
    assert 0 <= batch.min() <= batch.max() <= 255


def test_brain_rejects_corrupt_image_and_missing_artifact(tmp_path):
    corrupt = tmp_path / "bad.png"
    corrupt.write_bytes(b"not an image")
    model = BrainTumorModel(model_path=tmp_path / "missing.h5")

    with pytest.raises(ValueError, match="readable image"):
        model._preprocess_image(corrupt)
    with pytest.raises(RuntimeError, match="artifact is unavailable"):
        model.load_model()


def test_brain_output_mapping_matches_training_class_order(tmp_path):
    path = tmp_path / "synthetic.png"
    create_test_png(path)

    class FakeModel:
        def predict(self, batch, verbose=0):
            assert batch.shape == (1, 128, 128, 3)
            return np.array([[0.05, 0.1, 0.25, 0.6]])

    model = BrainTumorModel(model_path=tmp_path / "not-loaded.h5")
    model._model = FakeModel()
    result = model.predict(path)
    assert result["predicted_index"] == 3
    assert result["predicted_class"] == "pituitary"
    assert set(result["probabilities"]) == {
        "glioma", "meningioma", "no_tumor", "pituitary"
    }
