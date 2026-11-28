from typing import Dict, Any, Optional
from datetime import datetime, timezone
import math
from app.core.managers.database_manager import db_manager
from app.core.managers.model_manager import model_manager

class PredictionService:    # Handles prediction logic for heart disease and brain tumor
    # Uses ModelManager to access models and DatabaseManager to log results
    def __init__(self) -> None:
        self.db = db_manager
        self.models = model_manager
        
    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
    
    def _parse_float(self, value: Any, field_name: str) -> float:
        if value is None or not str(value).strip():
            raise ValueError(f"{field_name} is required.")
        try:
            parsed = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{field_name} must be a number.") from error
        if not math.isfinite(parsed):
            raise ValueError(f"{field_name} must be a finite number.")
        return parsed
    
    def predict_heart_disease(self, form_data: Dict[str, str], user_id: Optional[int]) -> Dict[str, Any]:
        """
        Take raw form data -> build feature dict -> call HeartDiseaseModel ->
        log prediction (if user_id) -> return structured result + log_id.
        Raises RuntimeError if model fails or prediction fails.
        """

        try:
            # --------------------
            # 1) Parse inputs
            # --------------------
            # --- Parse numeric fields (adapt to your form names) ---
            age = self._parse_float(form_data.get("age"), "age")
            trestbps = self._parse_float(form_data.get("trestbps"), "trestbps")
            chol = self._parse_float(form_data.get("chol"), "chol")
            thalach = self._parse_float(form_data.get("thalach"), "thalach")
            oldpeak = self._parse_float(form_data.get("oldpeak"), "oldpeak")
            ca = self._parse_float(form_data.get("ca"), "ca")

            # --- Parse binary / categorical fields ---
            sex = self._parse_float(form_data.get("sex"), "sex")
            fbs = self._parse_float(form_data.get("fbs"), "fbs")
            exang = self._parse_float(form_data.get("exang"), "exang")

            # Chest pain type, restecg, slope, thal – assuming they come as numeric codes
            cp = self._parse_float(form_data.get("cp"), "cp")
            restecg = self._parse_float(form_data.get("restecg"), "restecg")
            slope = self._parse_float(form_data.get("slope"), "slope")
            thal = self._parse_float(form_data.get("thal"), "thal")

            # Build features dict (keys must match training script)
            features = {
                "age": age,
                "sex": sex,
                "cp": cp,
                "trestbps": trestbps,
                "chol": chol,
                "fbs": fbs,
                "restecg": restecg,
                "thalach": thalach,
                "exang": exang,
                "oldpeak": oldpeak,
                "slope": slope,
                "ca": ca,
                "thal": thal,
            }

            numeric_ranges = {
                "age": (1, 120),
                "trestbps": (30, 300),
                "chol": (50, 700),
                "thalach": (30, 250),
                "oldpeak": (0, 10),
            }
            for name, (minimum, maximum) in numeric_ranges.items():
                if not minimum <= features[name] <= maximum:
                    raise ValueError(f"{name} must be between {minimum} and {maximum}.")

            categories = {
                "sex": {0, 1},
                "cp": {0, 1, 2, 3},
                "fbs": {0, 1},
                "restecg": {0, 1, 2},
                "exang": {0, 1},
                "slope": {0, 1, 2},
                "ca": {0, 1, 2, 3, 4},
                "thal": {0, 1, 2, 3},
            }
            for name, allowed_values in categories.items():
                value = features[name]
                if not value.is_integer() or int(value) not in allowed_values:
                    allowed = ", ".join(str(item) for item in sorted(allowed_values))
                    raise ValueError(f"{name} must be one of: {allowed}.")

            # --------------------
            # 2) Predict
            # --------------------
            try:
                heart_model = self.models.get_heart_model()
                risk_label, probability = heart_model.predict(features)
            except RuntimeError as e:
                raise RuntimeError(f"Heart disease model error: {str(e)}")
            except Exception as e:
                print(f"[ERROR] PredictionService.predict_heart_disease: Model prediction failed: {e}")
                raise RuntimeError("Heart disease prediction failed. Please try again later.")

            # Short summary for DB
            input_summary = (
                f"age={age}, sex={sex}, cp={cp}, trestbps={trestbps}, chol={chol}, "
                f"fbs={fbs}, restecg={restecg}, thalach={thalach}, exang={exang}, "
                f"oldpeak={oldpeak}, slope={slope}, ca={ca}, thal={thal}"
            )

            # --------------------
            # 3) Log to DB + get log_id
            # --------------------
            log_id: Optional[int] = None

            if user_id is not None:
                try:
                    # Insert log and get the inserted row ID in the same transaction
                    log_id = self.db.execute_and_get_id(
                        """
                        INSERT INTO prediction_logs (
                            user_id, model_type, input_summary,
                            prediction_result, probability, created_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            user_id,
                            "heart_disease",
                            input_summary,
                            risk_label,
                            float(probability),
                            self._now_iso(),
                        ),
                    )
                except Exception as e:
                    print(f"[ERROR] PredictionService.predict_heart_disease: Failed to log prediction: {e}")
                    # Continue without log_id if logging fails

            # --------------------
            # 4) Return result dict (used in templates)
            # --------------------
            return {
                "risk_label": risk_label,
                "probability": probability,
                "features": features,
                "input_summary": input_summary,
                "suggestion": self._generate_heart_suggestion(risk_label),
                "log_id": log_id,
            }
        except (RuntimeError, ValueError):
            raise
        except Exception as e:
            print(f"[ERROR] PredictionService.predict_heart_disease: Unexpected error: {type(e).__name__}: {e}")
            import traceback
            print(f"[ERROR] Traceback: {traceback.format_exc()}")
            raise RuntimeError("An unexpected error occurred during heart disease prediction. Please try again.")

    def _generate_heart_suggestion(self, risk_label: str) -> str: # Treatment suggestion
        if risk_label == "High":
            return (
                "The legacy model output falls in its HIGH score band. This score "
                "is not calibrated to estimate future disease risk and is not a "
                "diagnosis. Discuss health concerns with a qualified clinician."
            )
        elif risk_label == "Medium":
            return (
                "The legacy model output falls in its MEDIUM score band. This score "
                "is not calibrated to estimate future disease risk. A healthcare "
                "professional can interpret your measurements in context."
            )
        else:
            return (
                "The legacy model output falls in its LOW score band. This does not "
                "rule out heart disease or replace medical evaluation. Discuss any "
                "symptoms or concerns with a qualified clinician."
            )
    
    def predict_brain_tumor(self, image_path: str, user_id: Optional[int]) -> Dict[str, Any]:
        """
        Take an MRI image path -> call BrainTumorModel -> log prediction -> return result.
        Raises RuntimeError if model fails or prediction fails.
        """
        try:
            # Get brain model
            try:
                brain_model = self.models.get_brain_model()
            except RuntimeError as e:
                raise RuntimeError(f"Brain tumor model error: {str(e)}")
            
            # Run prediction
            try:
                model_result = brain_model.predict(image_path)
            except RuntimeError:
                raise
            except FileNotFoundError as e:
                print(f"[ERROR] PredictionService.predict_brain_tumor: Image file not found: {e}")
                raise RuntimeError("Image file not found. Please ensure the file was uploaded correctly.")
            except ValueError as e:
                print(f"[ERROR] PredictionService.predict_brain_tumor: Image preprocessing error: {e}")
                raise RuntimeError(f"Error processing image: {str(e)}. Please ensure you're uploading a valid image file.")
            except Exception as e:
                print(f"[ERROR] PredictionService.predict_brain_tumor: Model prediction failed: {e}")
                raise RuntimeError("Brain tumor prediction failed. Please try again later.")
            
            predicted_class: str = model_result.get("predicted_class", "unknown")
            probability: float = float(model_result.get("probability", 0.0))
            probabilities: Dict[str, float] = model_result.get("probabilities", {})
            
            # Decide if this is considered "tumor" or "no_tumor"
            tumor_classes = {"glioma", "meningioma", "pituitary"}
            is_tumor = predicted_class in tumor_classes
            
            # Build a short input summary for logging
            input_summary = "Uploaded MRI image"

            # --------------------
            # Log prediction in DB + get log_id
            # --------------------
            log_id: Optional[int] = None

            if user_id is not None:
                try:
                    # Insert log and get the inserted row ID in the same transaction
                    log_id = self.db.execute_and_get_id(
                        """
                        INSERT INTO prediction_logs (
                            user_id, model_type, input_summary,
                            prediction_result, probability, created_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            user_id,
                            "brain_tumor_multiclass",
                            input_summary,
                            predicted_class,
                            probability,
                            self._now_iso(),
                        ),
                    )
                except Exception as e:
                    print(f"[ERROR] PredictionService.predict_brain_tumor: Failed to log prediction: {e}")
                    # Continue without log_id if logging fails

            # Build a user-friendly suggestion message
            suggestion = self._generate_brain_suggestion(predicted_class, is_tumor, probability)

            return {
                "predicted_class": predicted_class,
                "probability": probability,
                "probabilities": probabilities,
                "is_tumor": is_tumor,
                "input_summary": input_summary,
                "suggestion": suggestion,
                "log_id": log_id,
            }
        except RuntimeError:
            # Re-raise RuntimeErrors as-is (they have user-friendly messages)
            raise
        except Exception as e:
            print(f"[ERROR] PredictionService.predict_brain_tumor: Unexpected error: {type(e).__name__}: {e}")
            import traceback
            print(f"[ERROR] Traceback: {traceback.format_exc()}")
            raise RuntimeError("An unexpected error occurred during brain tumor prediction. Please try again.")

    def _generate_brain_suggestion(
        self,
        predicted_class: str,
        is_tumor: bool,
        probability: float,
    ) -> str:

        prob_pct = round(probability * 100)

        if predicted_class == "no_tumor":
            return (
                f"The model's highest confidence class is 'no_tumor' "
                f"with an estimated probability of about {prob_pct}%. "
                "This does not guarantee that no abnormality exists. "
                "If you have any symptoms or concerns, please consult a neurologist or radiologist."
            )

        # tumor classes
        base_msg = (
            f"The model suggests the MRI is most consistent with '{predicted_class}' "
            f"with an estimated probability of about {prob_pct}%. "
            "This is NOT a clinical diagnosis."
        )

        follow_up = (
            "You should promptly consult a qualified neurologist or neurosurgeon, "
            "and have this MRI evaluated by a radiologist for a professional interpretation."
        )

        return base_msg + " " + follow_up
    
# Global instance used by routes
prediction_service = PredictionService()
