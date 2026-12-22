"""Inference adapters for the frozen Phase 04-06 models."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from app.core.managers.selected_model_manager import PROJECT_ROOT, selected_model_manager


SCHEMA_PATHS = {
    "cardiovascular": PROJECT_ROOT / "data/manifests/cardiovascular/feature_schema.json",
    "diabetes": PROJECT_ROOT / "data/manifests/diabetes/feature_schema.json",
    "kidney": PROJECT_ROOT / "data/manifests/kidney/feature_schema.json",
}
MODEL_IDS = {
    "cardiovascular": "cardiovascular_catboost",
    "diabetes": "diabetes_catboost",
    "kidney": "kidney_catboost",
}
DIABETES_FIELD_LABELS = {
    "HighBP": "High blood pressure",
    "HighChol": "High cholesterol",
    "CholCheck": "Cholesterol check in the past five years",
    "BMI": "Body mass index",
    "Smoker": "Smoked at least 100 cigarettes in lifetime",
    "Stroke": "Ever told of a stroke",
    "HeartDiseaseorAttack": "History of coronary heart disease or heart attack",
    "PhysActivity": "Physical activity in past 30 days",
    "Fruits": "Fruit at least once daily",
    "Veggies": "Vegetables at least once daily",
    "HvyAlcoholConsump": "Heavy alcohol consumption indicator",
    "AnyHealthcare": "Healthcare coverage",
    "NoDocbcCost": "Could not see a doctor due to cost in past year",
    "GenHlth": "Self-rated general health (1 excellent to 5 poor)",
    "MentHlth": "Days of poor mental health in past 30 days",
    "PhysHlth": "Days of poor physical health in past 30 days",
    "DiffWalk": "Serious difficulty walking or climbing stairs",
    "Sex": "Sex code (0 female, 1 male)",
    "Age": "Age band (1: 18–24 through 13: 80 or older)",
}
KIDNEY_MINIMUM_OBSERVED = 22
CARDIOVASCULAR_BMI_BOUNDS = (12.0, 80.0)
DIABETES_INTEGER_RANGES: dict[str, tuple[int, int]] = {
    "BMI": (12, 98),
    "GenHlth": (1, 5),
    "MentHlth": (0, 30),
    "PhysHlth": (0, 30),
    "Age": (1, 13),
}
KIDNEY_NUMERIC_BOUNDS: dict[str, tuple[int | float, int | float]] = {
    "age": (0, 120),
    "bp": (20, 300),
    "bgr": (10, 1500),
    "bu": (0.5, 500),
    "sc": (0.1, 100),
    "sod": (80, 220),
    "pot": (1, 20),
    "hemo": (1, 30),
    "pcv": (5, 80),
    "wc": (100, 500000),
    "rc": (0.5, 15),
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _finite_number(value: Any, name: str) -> float:
    if value is None or isinstance(value, bool) or str(value).strip() == "":
        raise ValueError(f"{name} is required.")
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be numeric.") from error
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite.")
    return number


class SelectedAssessmentService:
    """Validate model inputs, run frozen models, and return API-safe results."""

    def __init__(self, manager=selected_model_manager) -> None:
        self.models = manager
        self._schemas: dict[str, dict[str, Any]] = {}

    def schema(self, module: str) -> dict[str, Any]:
        if module not in SCHEMA_PATHS:
            raise ValueError("Unknown assessment module.")
        if module not in self._schemas:
            self._schemas[module] = json.loads(SCHEMA_PATHS[module].read_text(encoding="utf-8"))
        return self._schemas[module]

    def model_features(self, module: str) -> list[str]:
        """Return the feature order bound to the selected, checksum-verified model."""
        if module not in MODEL_IDS:
            raise ValueError("Unknown assessment module.")
        schema = self.schema(module)
        model_schema = self.models.model_metadata(MODEL_IDS[module]).get("input_schema", {})
        features = list(model_schema.get("features") or schema.get("feature_order", []))
        if not features or len(features) != len(set(features)):
            raise RuntimeError(f"The selected {module} model feature schema is invalid.")
        if not set(features).issubset(set(schema.get("feature_order", []))):
            raise RuntimeError(f"The selected {module} model uses features absent from its dataset schema.")
        return features

    def kidney_minimum_observed(self) -> int:
        input_schema = self.models.model_metadata(MODEL_IDS["kidney"]).get("input_schema", {})
        minimum = int(input_schema.get("minimum_observed_features", KIDNEY_MINIMUM_OBSERVED))
        total = len(self.model_features("kidney"))
        if minimum < 1 or minimum > total:
            raise RuntimeError("The selected kidney model completeness policy is invalid.")
        return minimum

    def input_schema(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for module in SCHEMA_PATHS:
            schema = self.schema(module)
            model_features = self.model_features(module)
            feature_by_name = {feature["name"]: feature for feature in schema.get("features", [])}
            fields = []
            for name in model_features:
                feature = feature_by_name.get(name)
                if feature is None:
                    raise RuntimeError(f"The selected {module} feature {name} has no input descriptor.")
                categories = feature.get("accepted_categories") or feature.get("categories")
                if module == "diabetes" and name == "Sex":
                    categories = {"0": "female", "1": "male"}
                label = feature.get("user_facing_label") or DIABETES_FIELD_LABELS.get(name) or name.replace("_", " ").title()
                constraints: dict[str, Any] = {}
                if module == "cardiovascular":
                    constraints = {
                        "age_years": {"minimum": 1, "maximum": 120},
                        "height": {"minimum": 55, "maximum": 250},
                        "weight": {"minimum": 20, "maximum": 350},
                        "ap_hi": {"minimum": 50, "maximum": 300},
                        "ap_lo": {"minimum": 20, "maximum": 200, "maximum_relation": "must not exceed ap_hi"},
                    }.get(name, {})
                elif module == "diabetes" and name in DIABETES_INTEGER_RANGES:
                    low, high = DIABETES_INTEGER_RANGES[name]
                    constraints = {"minimum": low, "maximum": high, "integer": True}
                    if name == "Age":
                        constraints["meaning"] = "ordered age band, not age in years"
                elif module == "kidney" and name in KIDNEY_NUMERIC_BOUNDS:
                    low, high = KIDNEY_NUMERIC_BOUNDS[name]
                    constraints = {"minimum": low, "maximum": high}
                    if name != "age":
                        constraints["unit"] = "not specified by verified source"
                fields.append({
                    "name": name,
                    "label": label,
                    "type": "number" if feature.get("dtype") in {"numeric", "integer"} else "select",
                    "unit": feature.get("unit"),
                    "required": module != "kidney",
                    "categories": categories,
                    "constraints": constraints,
                    "missing_value_policy": feature.get("missing_value_policy"),
                    "help": feature.get("description") or feature.get("medical_meaning"),
                })
            if module == "cardiovascular":
                fields = [field for field in fields if field["name"] not in {"bmi", "pulse_pressure"}]
                for field in fields:
                    if field["name"] in {"height", "weight"}:
                        field["required"] = True
            result[module] = {"fields": fields, "target": schema.get("target"), "limitations": self._limitations(MODEL_IDS[module])}
            if module == "cardiovascular":
                min_bmi, max_bmi = CARDIOVASCULAR_BMI_BOUNDS
                result[module]["derived_constraints"] = {
                    "bmi": {"minimum": int(min_bmi), "maximum": int(max_bmi), "unit": "kg/m^2"}
                }
            if module == "kidney":
                minimum_observed = self.kidney_minimum_observed()
                result[module]["completeness_policy"] = {
                    "minimum_observed_features": minimum_observed,
                    "total_features": len(model_features),
                    "note": "Model-input gate evaluated on internal development folds; it does not establish clinical validity.",
                }
        return result

    @staticmethod
    def _check_fields(data: Mapping[str, Any], expected: set[str], module: str) -> None:
        if not isinstance(data, Mapping):
            raise ValueError("A JSON object is required.")
        extra = set(data) - expected
        if extra:
            raise ValueError(f"Unexpected {module} fields: {', '.join(sorted(map(str, extra)))}.")

    @staticmethod
    def _integer_category(value: Any, name: str, choices: set[int]) -> int:
        number = _finite_number(value, name)
        if not number.is_integer() or int(number) not in choices:
            raise ValueError(f"{name} must be one of {', '.join(map(str, sorted(choices)))}.")
        return int(number)

    def prepare_cardiovascular(self, data: Mapping[str, Any]) -> dict[str, Any]:
        fields = {"age_years", "gender", "height", "weight", "ap_hi", "ap_lo", "cholesterol", "gluc", "smoke", "alco", "active"}
        self._check_fields(data, fields, "cardiovascular")
        missing = fields - set(data)
        if missing:
            raise ValueError(f"Missing required cardiovascular fields: {', '.join(sorted(missing))}.")
        age = _finite_number(data["age_years"], "age_years")
        height = _finite_number(data["height"], "height")
        weight = _finite_number(data["weight"], "weight")
        systolic = _finite_number(data["ap_hi"], "ap_hi")
        diastolic = _finite_number(data["ap_lo"], "ap_lo")
        if not 1 <= age <= 120:
            raise ValueError("age_years must be between 1 and 120.")
        if not 55 <= height <= 250 or not 20 <= weight <= 350:
            raise ValueError("Height or weight is outside the supported input range.")
        if not 50 <= systolic <= 300 or not 20 <= diastolic <= 200 or diastolic > systolic:
            raise ValueError("Blood pressure values are invalid; diastolic must not exceed systolic.")
        bmi = weight / ((height / 100.0) ** 2)
        min_bmi, max_bmi = CARDIOVASCULAR_BMI_BOUNDS
        if not min_bmi <= bmi <= max_bmi:
            raise ValueError(
                f"Height and weight combination produces an implausible BMI (supported range is {int(min_bmi)} to {int(max_bmi)} kg/m²)."
            )
        values: dict[str, Any] = {
            "age_years": age,
            "gender": self._integer_category(data["gender"], "gender", {1, 2}),
            "height": height,
            "weight": weight,
            "ap_hi": systolic,
            "ap_lo": diastolic,
            "cholesterol": self._integer_category(data["cholesterol"], "cholesterol", {1, 2, 3}),
            "gluc": self._integer_category(data["gluc"], "gluc", {1, 2, 3}),
            "smoke": self._integer_category(data["smoke"], "smoke", {0, 1}),
            "alco": self._integer_category(data["alco"], "alco", {0, 1}),
            "active": self._integer_category(data["active"], "active", {0, 1}),
        }
        values["bmi"] = bmi
        values["pulse_pressure"] = systolic - diastolic
        return values

    def prepare_diabetes(self, data: Mapping[str, Any]) -> dict[str, Any]:
        schema = self.schema("diabetes")
        features = self.model_features("diabetes")
        self._check_fields(data, set(features), "diabetes")
        missing = set(features) - set(data)
        if missing:
            raise ValueError(f"Missing required diabetes fields: {', '.join(sorted(missing))}.")
        result: dict[str, Any] = {}
        binary = set(schema["categorical_features"])
        for name in features:
            number = _finite_number(data[name], name)
            if not number.is_integer():
                raise ValueError(f"{name} must be an integer category or value.")
            value = int(number)
            if name in binary and value not in {0, 1}:
                raise ValueError(f"{name} must be 0 or 1.")
            if name in DIABETES_INTEGER_RANGES:
                low, high = DIABETES_INTEGER_RANGES[name]
                if not low <= value <= high:
                    raise ValueError(f"{name} must be between {low} and {high}.")
            result[name] = value
        return result

    def prepare_kidney(self, data: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        schema = self.schema("kidney")
        features = self.model_features("kidney")
        self._check_fields(data, set(features), "kidney")
        categorical = set(schema["categorical_features"])
        allowed: dict[str, set[str]] = {}
        for feature in schema["features"]:
            if feature["name"] in categorical:
                allowed[feature["name"]] = set(map(str, feature.get("accepted_categories") or []))
        values: dict[str, Any] = {}
        observed = 0
        for name in features:
            raw = data.get(name)
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                values[name] = "__MISSING__" if name in categorical else float("nan")
                continue
            if name in categorical:
                if isinstance(raw, (bool, dict, list)):
                    raise ValueError(f"{name} must be one of the documented categories or null.")
                value = str(raw).strip().lower()
                if value not in allowed.get(name, set()):
                    raise ValueError(f"{name} must be one of the documented categories or null.")
                values[name] = value
            else:
                number = _finite_number(raw, name)
                bounds = KIDNEY_NUMERIC_BOUNDS.get(name)
                if bounds is not None:
                    low, high = bounds
                    if not low <= number <= high:
                        raise ValueError(f"{name} must be between {low} and {high}.")
                elif number < 0:
                    raise ValueError(f"{name} cannot be negative.")
                values[name] = number
            observed += 1
        minimum_observed = self.kidney_minimum_observed()
        if observed < minimum_observed:
            raise ValueError(
                f"At least {minimum_observed} of {len(features)} kidney features are required; received {observed}."
            )
        completeness = {"observed": observed, "total": len(features), "fraction": observed / len(features)}
        return values, completeness

    def _pool(self, model_id: str, values: dict[str, Any]):
        import pandas as pd
        from catboost import Pool

        schema = self.models.model_metadata(model_id)["input_schema"]
        features = list(schema["features"])
        frame = pd.DataFrame([{name: values[name] for name in features}], columns=features)
        for name in schema.get("categorical_features", []):
            frame[name] = frame[name].map(lambda value: "__MISSING__" if value == "__MISSING__" else str(value))
        pool = Pool(frame, cat_features=list(schema.get("categorical_features", [])), feature_names=features)
        return frame, pool

    def _explanation(self, model, pool, values: dict[str, Any], model_id: str) -> dict[str, Any]:
        shap = model.get_feature_importance(pool, type="ShapValues")[0]
        feature_names = list(self.models.model_metadata(model_id)["input_schema"]["features"])
        rows = []
        for index, name in enumerate(feature_names):
            contribution = float(shap[index])
            rows.append({
                "name": name,
                "display_name": DIABETES_FIELD_LABELS.get(name, name.replace("_", " ").title()),
                "value": None if isinstance(values[name], float) and math.isnan(values[name]) else values[name],
                "contribution": contribution,
                "direction": "increases_model_score" if contribution > 0 else "decreases_model_score" if contribution < 0 else "neutral",
            })
        rows.sort(key=lambda item: abs(item["contribution"]), reverse=True)
        return {"method": "CatBoost SHAP", "output_scale": "raw_margin_for_positive_class", "causal_interpretation": False, "features": rows[:6]}

    def _limitations(self, model_id: str) -> list[str]:
        raw = self.models.model_metadata(model_id).get("limitations", [])
        if isinstance(raw, dict):
            return [str(value) for value in raw.values()]
        return [str(item) for item in raw]

    @staticmethod
    def _positive_score(model: Any, probabilities: Any, metadata: Mapping[str, Any], model_id: str) -> float:
        output_schema = metadata.get("output_schema") or {}
        expected_classes = list(output_schema.get("classes") or [])
        positive_class = output_schema.get("positive_class")
        if len(expected_classes) != 2 or positive_class not in expected_classes:
            raise RuntimeError(f"Output schema configuration is invalid for {model_id}.")

        expected_positive_index = expected_classes.index(positive_class)
        classes = getattr(model, "classes_", None)
        if classes is not None:
            actual_classes = [item.item() if hasattr(item, "item") else item for item in classes]
            if actual_classes == expected_classes:
                positive_index = expected_positive_index
            elif expected_classes == ["notckd", "ckd"] and positive_class == "ckd" and actual_classes == [0, 1]:
                positive_index = 1
            else:
                raise RuntimeError(f"Output class schema mismatch for {model_id}.")
        else:
            positive_index = expected_positive_index

        if len(probabilities) != 1 or len(probabilities[0]) != 2:
            raise RuntimeError("The model returned an unexpected probability shape.")
        row = [float(probabilities[0][0]), float(probabilities[0][1])]
        if not all(math.isfinite(value) and -1e-6 <= value <= 1.0 + 1e-6 for value in row):
            raise RuntimeError("The model returned an invalid score.")
        if abs(sum(row) - 1.0) > 1e-3:
            raise RuntimeError("The model returned non-normalized class probabilities.")
        return row[positive_index]

    def assess_tabular(self, module: str, data: Mapping[str, Any]) -> dict[str, Any]:
        if module not in MODEL_IDS:
            raise ValueError("Unknown tabular assessment module.")
        model_id = MODEL_IDS[module]
        if module == "cardiovascular":
            values = self.prepare_cardiovascular(data)
            completeness = {"observed": 11, "total": 11, "fraction": 1.0}
        elif module == "diabetes":
            values = self.prepare_diabetes(data)
            completeness = {"observed": len(values), "total": len(values), "fraction": 1.0}
        else:
            values, completeness = self.prepare_kidney(data)

        model = self.models.get_catboost(model_id)
        metadata = self.models.model_metadata(model_id)
        _, pool = self._pool(model_id, values)
        probabilities = model.predict_proba(pool)
        score = self._positive_score(model, probabilities, metadata, model_id)
        threshold = float(metadata["threshold_metadata"]["threshold"])
        screening_result = "screen_positive" if score >= threshold else "screen_negative"
        module_label = {
            "cardiovascular": "Cardiovascular screening",
            "diabetes": "Diabetes & Prediabetes Screening",
            "kidney": "Chronic kidney disease screening",
        }[module]
        next_steps = [
            "Discuss the result and relevant measurements with a qualified healthcare professional.",
            "Seek medical care promptly for concerning symptoms regardless of this screening result.",
        ]
        return {
            "module": module,
            "created_at": _now_iso(),
            "model": {
                "id": model_id,
                "architecture": metadata["architecture"],
                "version": metadata["training_run_id"],
                "artifact_sha256": metadata["artifact_sha256"],
            },
            "result": {
                "label": module_label,
                "classification": screening_result,
                "model_score": score,
                "decision_threshold": threshold,
                "calibrated": False,
            },
            "inputs": values,
            "input_completeness": completeness,
            "explanation": self._explanation(model, pool, values, model_id),
            "limitations": self._limitations(model_id),
            "next_steps": next_steps,
        }


selected_assessment_service = SelectedAssessmentService()
