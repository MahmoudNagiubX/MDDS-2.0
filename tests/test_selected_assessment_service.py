import pytest

from app.services.prediction.selected_assessment_service import SelectedAssessmentService


@pytest.fixture
def service():
    return SelectedAssessmentService()


def test_cardiovascular_features_match_model_order_and_engineer_values(service):
    values = service.prepare_cardiovascular({
        "age_years": 50,
        "gender": 1,
        "height": 170,
        "weight": 70,
        "ap_hi": 130,
        "ap_lo": 80,
        "cholesterol": 2,
        "gluc": 1,
        "smoke": 0,
        "alco": 0,
        "active": 1,
    })
    assert values["bmi"] == pytest.approx(70 / 1.7**2)
    assert values["pulse_pressure"] == 50
    assert list(values) == [
        "age_years", "gender", "height", "weight", "ap_hi", "ap_lo",
        "cholesterol", "gluc", "smoke", "alco", "active", "bmi", "pulse_pressure",
    ]


def test_cardiovascular_rejects_invalid_pressure_and_unknown_fields(service):
    request = {
        "age_years": 50, "gender": 1, "height": 170, "weight": 70,
        "ap_hi": 80, "ap_lo": 90, "cholesterol": 2, "gluc": 1,
        "smoke": 0, "alco": 0, "active": 1,
    }
    with pytest.raises(ValueError, match="diastolic"):
        service.prepare_cardiovascular(request)
    request["patient_id"] = 4
    with pytest.raises(ValueError, match="Unexpected"):
        service.prepare_cardiovascular(request)


def test_diabetes_keeps_age_as_band_and_validates_all_features(service):
    request = {name: 0 for name in service.model_features("diabetes")}
    request.update({"BMI": 28, "GenHlth": 3, "MentHlth": 0, "PhysHlth": 4, "Sex": 1, "Age": 8})
    values = service.prepare_diabetes(request)
    assert values["Age"] == 8
    assert values["Sex"] == 1
    assert len(values) == 13
    with pytest.raises(ValueError, match="Unexpected diabetes fields: Income"):
        service.prepare_diabetes({**request, "Income": 5})
    with pytest.raises(ValueError, match="Age"):
        service.prepare_diabetes({name: value for name, value in request.items() if name != "Age"})
    request["Age"] = 14
    with pytest.raises(ValueError, match="Age"):
        service.prepare_diabetes(request)


def test_kidney_missing_values_remain_explicit_and_completeness_is_reported(service):
    schema = service.schema("kidney")
    request = {name: None for name in schema["feature_order"]}
    request.update({
        "age": 50, "bp": 80, "bgr": 121, "bu": 36, "sc": 1.2, "sod": 140,
        "pot": 4.5, "hemo": 13, "pcv": 40, "wc": 8000, "rc": 4.5,
        "sg": "1.020", "su": "0", "pc": "normal", "pcc": "notpresent",
        "ba": "notpresent", "htn": "no", "dm": "no", "cad": "no",
        "appet": "good", "pe": "no", "ane": "no",
    })
    values, completeness = service.prepare_kidney(request)
    assert values["al"] == "__MISSING__"
    assert values["rbc"] == "__MISSING__"
    assert values["sg"] == "1.020"
    assert completeness["observed"] == 22


def test_kidney_rejects_effectively_empty_assessment(service):
    schema = service.schema("kidney")
    with pytest.raises(ValueError, match="At least 22"):
        service.prepare_kidney({name: None for name in schema["feature_order"]})


def test_feature_schema_endpoint_source_has_diabetes_age_explanation(service):
    diabetes = service.input_schema()["diabetes"]
    age = next(field for field in diabetes["fields"] if field["name"] == "Age")
    sex = next(field for field in diabetes["fields"] if field["name"] == "Sex")
    assert "Age band" in age["label"]
    assert sex["categories"] == {"0": "female", "1": "male"}
    diabetes_names = [field["name"] for field in diabetes["fields"]]
    assert len(diabetes_names) == 13
    assert not {"Education", "Income", "CholCheck", "Fruits", "Veggies"}.intersection(diabetes_names)
    kidney = service.input_schema()["kidney"]
    assert len(kidney["fields"]) == 24
    assert kidney["completeness_policy"]["minimum_observed_features"] == 22


class _SpyModelManager:
    def __init__(self):
        self.called_models = []

    def get_catboost(self, model_id):
        self.called_models.append(model_id)
        raise AssertionError(f"Inference must not run for invalid inputs ({model_id})")

    @staticmethod
    def model_metadata(model_id):
        from app.core.managers.selected_model_manager import selected_model_manager

        return selected_model_manager.model_metadata(model_id)


def _valid_cardio():
    return {
        "age_years": 50,
        "gender": 1,
        "height": 170,
        "weight": 70,
        "ap_hi": 130,
        "ap_lo": 80,
        "cholesterol": 2,
        "gluc": 1,
        "smoke": 0,
        "alco": 0,
        "active": 1,
    }


def _valid_diabetes(service):
    request = {name: 0 for name in service.model_features("diabetes")}
    request.update({
        "BMI": 28,
        "GenHlth": 3,
        "MentHlth": 0,
        "PhysHlth": 4,
        "Sex": 1,
        "Age": 8,
    })
    return request


def _valid_kidney(service):
    schema = service.schema("kidney")
    request = {name: None for name in schema["feature_order"]}
    request.update({
        "age": 50,
        "bp": 80,
        "bgr": 121,
        "bu": 36,
        "sc": 1.2,
        "sod": 140,
        "pot": 4.5,
        "hemo": 13,
        "pcv": 40,
        "wc": 8000,
        "rc": 4.5,
        "sg": "1.020",
        "al": "2",
        "su": "0",
        "rbc": "normal",
        "pc": "normal",
        "pcc": "notpresent",
        "ba": "notpresent",
        "htn": "no",
        "dm": "no",
        "cad": "no",
        "appet": "good",
        "pe": "no",
        "ane": "no",
    })
    return request


def test_cardiovascular_rejects_implausible_bmi_before_inference():
    spy = _SpyModelManager()
    service = SelectedAssessmentService(manager=spy)

    too_low = {**_valid_cardio(), "height": 250, "weight": 20}
    with pytest.raises(ValueError, match="implausible BMI"):
        service.assess_tabular("cardiovascular", too_low)

    too_high = {**_valid_cardio(), "height": 55, "weight": 350}
    with pytest.raises(ValueError, match="implausible BMI"):
        service.assess_tabular("cardiovascular", too_high)

    bad_bp = {**_valid_cardio(), "ap_hi": 90, "ap_lo": 110}
    with pytest.raises(ValueError, match="diastolic"):
        service.assess_tabular("cardiovascular", bad_bp)

    assert spy.called_models == []


def test_diabetes_rejects_decimal_bmi_bools_and_out_of_band_values_before_inference():
    spy = _SpyModelManager()
    service = SelectedAssessmentService(manager=spy)

    decimal_bmi = {**_valid_diabetes(service), "BMI": 29.4}
    with pytest.raises(ValueError, match="integer"):
        service.assess_tabular("diabetes", decimal_bmi)

    low_age = {**_valid_diabetes(service), "Age": 0}
    with pytest.raises(ValueError, match="Age"):
        service.assess_tabular("diabetes", low_age)

    bad_category = {**_valid_diabetes(service), "Sex": 2}
    with pytest.raises(ValueError, match="Sex"):
        service.assess_tabular("diabetes", bad_category)

    bool_input = {**_valid_diabetes(service), "HighBP": True}
    with pytest.raises(ValueError, match="required"):
        service.assess_tabular("diabetes", bool_input)

    assert spy.called_models == []


def test_kidney_enforces_broad_bounds_and_categories_before_inference():
    spy = _SpyModelManager()
    service = SelectedAssessmentService(manager=spy)

    for bad_field, bad_value in [
        ("sc", 500),
        ("pot", 100),
        ("wc", 5000000),
        ("bp", 900),
    ]:
        bad_payload = {**_valid_kidney(service), bad_field: bad_value}
        with pytest.raises(ValueError, match=bad_field):
            service.assess_tabular("kidney", bad_payload)

    bad_cat = {**_valid_kidney(service), "sg": "9.999"}
    with pytest.raises(ValueError, match="documented categories"):
        service.assess_tabular("kidney", bad_cat)

    bool_cat = {**_valid_kidney(service), "rbc": True}
    with pytest.raises(ValueError, match="documented categories"):
        service.assess_tabular("kidney", bool_cat)

    assert spy.called_models == []


def test_kidney_requires_at_least_22_observed_features_before_inference():
    spy = _SpyModelManager()
    service = SelectedAssessmentService(manager=spy)
    complete = _valid_kidney(service)
    twenty_one = {**complete, "ane": None, "pe": None, "appet": None}
    with pytest.raises(ValueError, match="At least 22 of 24.*received 21"):
        service.assess_tabular("kidney", twenty_one)
    twenty_two = {**complete, "ane": None, "pe": None}
    with pytest.raises(AssertionError, match="Inference must not run"):
        service.assess_tabular("kidney", twenty_two)
    assert spy.called_models == ["kidney_catboost"]


def test_kidney_inference_accepts_22_observed_inputs_without_fabricated_values(service):
    request = {**_valid_kidney(service), "ane": None, "pe": None}
    result = service.assess_tabular("kidney", request)
    assert result["input_completeness"]["observed"] == 22
    assert result["input_completeness"]["total"] == 24
    assert result["inputs"]["ane"] == "__MISSING__"
    assert result["inputs"]["pe"] == "__MISSING__"
    assert result["model"]["artifact_sha256"] == "7383062a13beb2149fea92241a8e2d7c38ab19501d4c653a205abeeadace890d"


def test_input_schema_surfaces_tightened_bounds_and_derived_constraints(service):
    schemas = service.input_schema()
    assert schemas["cardiovascular"]["derived_constraints"]["bmi"] == {
        "minimum": 12,
        "maximum": 80,
        "unit": "kg/m^2",
    }

    diabetes_fields = {field["name"]: field for field in schemas["diabetes"]["fields"]}
    assert diabetes_fields["BMI"]["constraints"] == {"minimum": 12, "maximum": 98, "integer": True}
    assert diabetes_fields["Age"]["constraints"]["integer"] is True
    assert all(field["required"] for field in schemas["diabetes"]["fields"])

    kidney_fields = {field["name"]: field for field in schemas["kidney"]["fields"]}
    assert kidney_fields["sc"]["constraints"] == {
        "minimum": 0.1,
        "maximum": 100,
        "unit": "not specified by verified source",
    }
    assert kidney_fields["age"]["constraints"] == {"minimum": 0, "maximum": 120}
    assert all(not field["required"] for field in schemas["kidney"]["fields"])


def test_assess_tabular_rejects_mismatched_classes_and_invalid_probabilities(service, monkeypatch):
    class BadClassModel:
        classes_ = [1, 0]

        def predict_proba(self, _pool):
            return [[0.4, 0.6]]

        def get_feature_importance(self, _pool, type=None):
            return [[0.0] * 14]

    monkeypatch.setattr(service.models, "get_catboost", lambda _model_id: BadClassModel())
    with pytest.raises(RuntimeError, match="Output class schema mismatch"):
        service.assess_tabular("cardiovascular", _valid_cardio())

    class BadShapeModel:
        classes_ = [0, 1]

        def predict_proba(self, _pool):
            return [[0.5]]

    monkeypatch.setattr(service.models, "get_catboost", lambda _model_id: BadShapeModel())
    with pytest.raises(RuntimeError, match="unexpected probability shape"):
        service.assess_tabular("cardiovascular", _valid_cardio())

    class BadProbModel:
        classes_ = [0, 1]

        def predict_proba(self, _pool):
            return [[0.2, 0.2]]

    monkeypatch.setattr(service.models, "get_catboost", lambda _model_id: BadProbModel())
    with pytest.raises(RuntimeError, match="non-normalized"):
        service.assess_tabular("cardiovascular", _valid_cardio())


def test_selected_catboost_models_preserve_expected_outputs(service):
    pytest.importorskip("catboost")

    cardio = service.assess_tabular("cardiovascular", _valid_cardio())
    assert list(service.models.get_catboost("cardiovascular_catboost").classes_) == [0, 1]
    assert cardio["result"]["classification"] == "screen_positive"
    assert cardio["result"]["model_score"] == pytest.approx(0.5388654117307157)
    assert cardio["result"]["decision_threshold"] == pytest.approx(0.37372343874295527)
    assert [f["name"] for f in cardio["explanation"]["features"][:3]] == ["ap_hi", "age_years", "cholesterol"]

    diabetes = service.assess_tabular("diabetes", _valid_diabetes(service))
    assert list(service.models.get_catboost("diabetes_catboost").classes_) == [0, 1]
    assert diabetes["result"]["classification"] == "screen_negative"
    assert diabetes["result"]["model_score"] == pytest.approx(0.37310981368385876)
    assert diabetes["result"]["decision_threshold"] == pytest.approx(0.4899683315732391)
    assert diabetes["model"]["artifact_sha256"] == "b3291876c02d39b81fea92971bb61c856209f883f75a75bda5d57df205e02653"
    assert [f["name"] for f in diabetes["explanation"]["features"][:3]] == ["GenHlth", "HighBP", "HighChol"]

    kidney = service.assess_tabular("kidney", _valid_kidney(service))
    assert list(service.models.get_catboost("kidney_catboost").classes_) == [0, 1]
    assert kidney["result"]["classification"] == "screen_negative"
    assert kidney["result"]["model_score"] == pytest.approx(0.41742754743588073)
    assert kidney["result"]["decision_threshold"] == pytest.approx(0.5837266230818311)
    assert kidney["model"]["artifact_sha256"] == "7383062a13beb2149fea92241a8e2d7c38ab19501d4c653a205abeeadace890d"
    assert [f["name"] for f in kidney["explanation"]["features"][:3]] == ["rbc", "sc", "pcv"]
