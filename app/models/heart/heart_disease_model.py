from typing import Dict, Tuple, Any, List
from pathlib import Path
import numpy as np
import joblib
import pandas as pd

class HeartDiseaseModel:    # Wrapper for the Heart Disease prediction model
    def __init__(self, model_path: str | None = None) -> None:
        
        if model_path is None:
            self.model_path = "app/data/saved_models/heart_model.pkl"
        else:
            self.model_path = model_path

        self.loaded_model: Any = None
        self.feature_names: List[str] = []

    @property
    def is_loaded(self) -> bool:
        return self.loaded_model is not None

    def load_model(self) -> None:   # Load the RandomForest model + feature names
        if self.loaded_model is not None:
            return  # already loaded

        bundle_path = Path(self.model_path)
        if not bundle_path.exists():
            raise FileNotFoundError(
                f"Heart model file not found at: {self.model_path}. "
                f"Make sure you ran the training script and saved the model."
            )

        bundle = joblib.load(bundle_path)
        self.loaded_model = bundle["model"]
        self.feature_names = bundle["feature_names"]

        if not self.feature_names:
            raise ValueError("Loaded heart model has empty feature_names list.")

    def predict(self, features: Dict[str, float]) -> Tuple[str, float]:
        # Returns -> (risk_label, probability_of_disease)
        self.load_model()

        # Build feature vector in correct order
        missing = [name for name in self.feature_names if name not in features]
        if missing:
            raise ValueError(f"Missing required model features: {', '.join(missing)}")

        row_values: list[float] = []
        for name in self.feature_names:
            try:
                value = float(features[name])
            except (TypeError, ValueError) as error:
                raise ValueError(f"Feature '{name}' must be numeric.") from error
            if not np.isfinite(value):
                raise ValueError(f"Feature '{name}' must be finite.")
            row_values.append(value)

        X = pd.DataFrame([row_values], columns=self.feature_names, dtype=float)

        # Predict probability of each class
        proba = self.loaded_model.predict_proba(X)[0]  # shape: (n_classes)
        if not np.isfinite(proba).all():
            raise RuntimeError("Heart model returned a non-finite probability.")

        # We assume class "1" = has disease; figure out which index that is
        classes = list(self.loaded_model.classes_)
        if 1 in classes:
            idx_disease = classes.index(1)
        elif "1" in classes:
            idx_disease = classes.index("1")
        elif len(classes) == 2:
            idx_disease = len(classes) - 1
        else:
            raise RuntimeError("Heart model does not have a disease class.")

        prob_disease = float(proba[idx_disease])

        # Map probability to simple risk label
        if prob_disease >= 0.7:
            label = "High"
        elif prob_disease >= 0.4:
            label = "Medium"
        else:
            label = "Low"

        return label, prob_disease
