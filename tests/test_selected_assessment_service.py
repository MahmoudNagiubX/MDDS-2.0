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
    schema = service.schema("diabetes")
    request = {name: 0 for name in schema["feature_order"]}
    request.update({"BMI": 28, "GenHlth": 3, "MentHlth": 0, "PhysHlth": 4, "Sex": 1, "Age": 8, "Education": 4, "Income": 5})
    values = service.prepare_diabetes(request)
    assert values["Age"] == 8
    assert values["Sex"] == 1
    assert len(values) == 21
    request["Age"] = 14
    with pytest.raises(ValueError, match="Age"):
        service.prepare_diabetes(request)


def test_kidney_missing_values_remain_explicit_and_completeness_is_reported(service):
    schema = service.schema("kidney")
    request = {name: None for name in schema["feature_order"]}
    request.update({"age": 50, "bp": 80, "bgr": 121, "bu": 36, "sc": 1.2, "sod": 140, "pot": 4.5, "hemo": 13, "pcv": 40, "wc": 8000, "rc": 4.5, "sg": "1.020"})
    values, completeness = service.prepare_kidney(request)
    assert values["al"] == "__MISSING__"
    assert values["rbc"] == "__MISSING__"
    assert values["sg"] == "1.020"
    assert completeness["observed"] == 12


def test_kidney_rejects_effectively_empty_assessment(service):
    schema = service.schema("kidney")
    with pytest.raises(ValueError, match="At least 12"):
        service.prepare_kidney({name: None for name in schema["feature_order"]})


def test_feature_schema_endpoint_source_has_diabetes_age_explanation(service):
    diabetes = service.input_schema()["diabetes"]
    age = next(field for field in diabetes["fields"] if field["name"] == "Age")
    sex = next(field for field in diabetes["fields"] if field["name"] == "Sex")
    assert "Age band" in age["label"]
    assert sex["categories"] == {"0": "female", "1": "male"}
