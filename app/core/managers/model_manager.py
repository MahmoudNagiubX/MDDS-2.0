import importlib.util
import os
from pathlib import Path
from typing import Optional

from app.models.brain.brain_tumor_model import BrainTumorModel
from app.models.heart.heart_disease_model import HeartDiseaseModel


APP_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = APP_DIR.parent


class ModelManager:
    """Load each legacy model once and keep its failure state for readiness checks."""

    def __init__(self) -> None:
        self._heart_model: Optional[HeartDiseaseModel] = None
        self._brain_model: Optional[BrainTumorModel] = None
        self._heart_model_error: Optional[str] = None
        self._brain_model_error: Optional[str] = None

    @property
    def model_dir(self) -> Path:
        """Resolve the configured artifact directory when it is used."""
        configured = os.getenv("MDDS_MODEL_DIR")
        if not configured:
            return APP_DIR / "data" / "saved_models"
        path = Path(configured).expanduser()
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def heart_model_path(self) -> Path:
        return self.model_dir / "heart_model.pkl"

    @property
    def brain_model_path(self) -> Path:
        return self.model_dir / "brain_tumor_cnn_multiclass.h5"

    def get_heart_model(self) -> HeartDiseaseModel:
        if self._heart_model is None and self._heart_model_error is None:
            try:
                model = HeartDiseaseModel(model_path=self.heart_model_path)
                model.load_model()
                self._heart_model = model
            except Exception as error:
                self._heart_model_error = type(error).__name__
                raise RuntimeError("Heart disease model is unavailable.") from error
        if self._heart_model is None:
            raise RuntimeError("Heart disease model is unavailable.")
        return self._heart_model

    def get_brain_model(self) -> BrainTumorModel:
        if self._brain_model is None and self._brain_model_error is None:
            try:
                self._brain_model = BrainTumorModel(model_path=self.brain_model_path)
            except Exception as error:
                self._brain_model_error = type(error).__name__
                raise RuntimeError("Brain tumor model is unavailable.") from error
        if self._brain_model is None:
            raise RuntimeError("Brain tumor model is unavailable.")
        return self._brain_model

    def readiness(self) -> dict[str, str]:
        heart_status = self._model_status(
            self._heart_model, self._heart_model_error, self.heart_model_path
        )
        if heart_status != "unavailable" and (
            importlib.util.find_spec("joblib") is None
            or importlib.util.find_spec("sklearn") is None
        ):
            heart_status = "unavailable"

        brain_status = self._model_status(
            self._brain_model, self._brain_model_error, self.brain_model_path
        )
        if brain_status != "unavailable" and importlib.util.find_spec("tensorflow") is None:
            brain_status = "unavailable"

        return {
            "heart_model": heart_status,
            "brain_model": brain_status,
        }

    @staticmethod
    def _model_status(model, error: Optional[str], path: Path) -> str:
        if (
            error is not None
            or not path.is_file()
            or getattr(model, "load_error", None) is not None
        ):
            return "unavailable"
        if model is not None and getattr(model, "is_loaded", False):
            return "ready"
        return "not_loaded"


model_manager = ModelManager()
