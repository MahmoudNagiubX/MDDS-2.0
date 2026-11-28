from __future__ import annotations
from pathlib import Path
from typing import Any, Dict, List
import numpy as np
from PIL import Image

from app.models.base_model import BaseDiseaseModel


class BrainTumorModel(BaseDiseaseModel):  # Wrapper around the trained 4-class CNN for brain tumor detection

    def __init__(
        self,
        model_path: str | Path | None = None,
        img_size: tuple[int, int] = (128, 128),
    ) -> None:
        # Locate app directory: .../Multi Disease Detection System/app
        app_dir = Path(__file__).resolve().parents[2]

        # Default model path (must match your training script)
        if model_path is None:
            model_path = app_dir / "data" / "saved_models" / "brain_tumor_cnn_multiclass.h5"

        # Initialize common base attributes (_model_path, _loaded_model)
        super().__init__(model_path)

        # Keep original public attribute for backward compatibility
        self.model_path: Path = self._model_path

        self.img_size: tuple[int, int] = img_size

        # Keras model instance used internally by this subclass
        self._model: Any = None
        self._load_error: str | None = None

        # Make sure this matches class_names from training
        self.class_names: List[str] = [
            "glioma",
            "meningioma",
            "no_tumor",
            "pituitary",
        ]
        
    def _ensure_model_loaded(self) -> None:
        if self._model is not None:
            return

        if self._load_error is not None:
            raise RuntimeError("Brain tumor model is unavailable.")

        if not self.model_path.exists():
            self._load_error = "FileNotFoundError"
            raise RuntimeError("Brain tumor model artifact is unavailable.")

        try:
            import tensorflow as tf
            self._model = tf.keras.models.load_model(self.model_path)
        except Exception as error:
            self._load_error = type(error).__name__
            raise RuntimeError("Brain tumor model could not be loaded.") from error
        print(f"[BrainTumorModel] Loaded model from: {self.model_path}")

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def load_error(self) -> str | None:
        return self._load_error

    def load_model(self) -> None:
        """Concrete implementation of the abstract load_model interface."""
        self._ensure_model_loaded()

    def _preprocess_image(self, image_path: str | Path) -> np.ndarray:
        """
        Preprocess image for model prediction.
        - Converts image path to Path object
        - Loads and resizes image to model input size (128x128)
        - Converts to RGB format
        - Returns pixel values in [0, 255] range (model has Rescaling layer)
        - Adds batch dimension
        """
        image_path = Path(image_path)

        if not image_path.exists():
            raise FileNotFoundError(f"Image not found at: {image_path}")

        try:
            with Image.open(image_path) as source:
                source.load()
                image = source.convert("RGB").resize(
                    (self.img_size[1], self.img_size[0]),
                    resample=Image.Resampling.BILINEAR,
                )
                pixels = np.asarray(image, dtype=np.float32)
        except Exception as error:
            raise ValueError("The uploaded file is not a readable image.") from error

        # The saved CNN contains a Rescaling(1/255) layer, so keep pixels in [0, 255].
        if pixels.size == 0 or not np.isfinite(pixels).all():
            raise ValueError("The image contains invalid pixel values.")
        if pixels.min() < 0 or pixels.max() > 255:
            raise ValueError("Image pixel values are outside the expected range.")

        image_batch = np.expand_dims(pixels, axis=0)
        expected_shape = (1,) + self.img_size + (3,)
        if image_batch.shape != expected_shape:
            raise ValueError(
                f"Unexpected image shape: {image_batch.shape}; expected {expected_shape}."
            )
        return image_batch

    def predict(self, image_path: str | Path) -> Dict[str, Any]:
        self._ensure_model_loaded()

        assert self._model is not None  # for type checkers

        # Preprocess image
        x = self._preprocess_image(image_path)

        # Model returns shape (1, num_classes); we take [0]
        raw_predictions = np.asarray(self._model.predict(x, verbose=0))
        if raw_predictions.shape != (1, len(self.class_names)):
            raise RuntimeError("Brain model returned an unexpected output shape.")
        preds = raw_predictions[0]

        # Convert to python floats
        preds = preds.astype("float64")
        if not np.isfinite(preds).all() or (preds < 0).any():
            raise RuntimeError("Brain model returned invalid probabilities.")
        pred_index = int(np.argmax(preds))
        probability = float(preds[pred_index])

        # Safety check: class_names length should match num_classes
        if pred_index < len(self.class_names):
            predicted_class = self.class_names[pred_index]
        else:
            predicted_class = f"class_{pred_index}"

        probabilities_dict: Dict[str, float] = {}
        for i, p in enumerate(preds):
            name = self.class_names[i] if i < len(self.class_names) else f"class_{i}"
            probabilities_dict[name] = float(p)

        return {
            "predicted_class": predicted_class,
            "predicted_index": pred_index,
            "probability": probability,
            "probabilities": probabilities_dict,
        }
