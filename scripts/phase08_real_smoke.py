"""Run an isolated end-to-end smoke check against the local frozen artifacts."""

from __future__ import annotations

import math
import importlib
import statistics
import tempfile
import time
from io import BytesIO
from pathlib import Path

import pandas as pd
import numpy as np
from PIL import Image

from app import create_app
from app.core.managers.database_manager import db_manager
from app.core.managers.selected_model_manager import PROJECT_ROOT, selected_model_manager
from app.services.chatbot.medical_tools import MedicalTools
from app.services.patient_workspace_service import patient_workspace_service
from app.services.prediction.selected_assessment_service import selected_assessment_service


CARDIOVASCULAR = {
    "age_years": 50, "gender": 1, "height": 170, "weight": 70,
    "ap_hi": 130, "ap_lo": 80, "cholesterol": 2, "gluc": 1,
    "smoke": 0, "alco": 0, "active": 1,
}
DIABETES = {
    "HighBP": 0, "HighChol": 0, "CholCheck": 1, "BMI": 25, "Smoker": 0,
    "Stroke": 0, "HeartDiseaseorAttack": 0, "PhysActivity": 1, "Fruits": 1,
    "Veggies": 1, "HvyAlcoholConsump": 0, "AnyHealthcare": 1, "NoDocbcCost": 0,
    "GenHlth": 2, "MentHlth": 0, "PhysHlth": 0, "DiffWalk": 0, "Sex": 1,
    "Age": 8, "Education": 4, "Income": 6,
}
KIDNEY = {
    "age": 50, "bp": 80, "bgr": 121, "bu": 36, "sc": 1.2, "sod": 140,
    "pot": 4.5, "hemo": 13, "pcv": 40, "wc": 8000, "rc": 4.5, "sg": "1.020",
    "al": "1", "su": "0", "rbc": "normal", "pc": "normal", "pcc": "notpresent",
    "ba": "notpresent", "htn": "no", "dm": "no", "cad": "no", "appet": "good",
    "pe": "no", "ane": "no",
}


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _record_time(timers: dict[str, float], key: str, started: float) -> None:
    timers[key] = timers.get(key, 0.0) + (time.perf_counter() - started) * 1000


def _time_method(owner, attribute: str, key: str, timers: dict[str, float]) -> None:
    original = getattr(owner, attribute)

    def measured(*args, **kwargs):
        started = time.perf_counter()
        try:
            return original(*args, **kwargs)
        finally:
            _record_time(timers, key, started)

    setattr(owner, attribute, measured)


def main() -> None:
    # Load and checksum-verify every frozen artifact before exercising routes.
    model_loading_ms: dict[str, float] = {}
    for model_id in ("cardiovascular_catboost", "diabetes_catboost", "kidney_catboost"):
        started = time.perf_counter()
        selected_model_manager.get_catboost(model_id)
        model_loading_ms[model_id] = round((time.perf_counter() - started) * 1000, 1)
    started = time.perf_counter()
    classifier, classifier_device, _ = selected_model_manager.get_torch_model("brain_efficientnet_b2")
    model_loading_ms["brain_efficientnet_b2"] = round((time.perf_counter() - started) * 1000, 1)
    started = time.perf_counter()
    segmenter, segmentation_device, _ = selected_model_manager.get_torch_model("brain_unet_resnet34")
    model_loading_ms["brain_unet_resnet34"] = round((time.perf_counter() - started) * 1000, 1)

    timers: dict[str, float] = {}
    for module, method in (("cardiovascular", "prepare_cardiovascular"), ("diabetes", "prepare_diabetes"), ("kidney", "prepare_kidney")):
        _time_method(selected_assessment_service, method, f"{module}_input_validation_preprocessing_ms", timers)
    _time_method(selected_assessment_service, "_pool", "catboost_pool_build_ms", timers)
    _time_method(selected_assessment_service, "_explanation", "catboost_shap_ms", timers)
    for model_id in ("cardiovascular_catboost", "diabetes_catboost", "kidney_catboost"):
        _time_method(selected_model_manager.get_catboost(model_id), "predict_proba", "catboost_inference_ms", timers)
    _time_method(patient_workspace_service, "create_assessment", "database_persistence_ms", timers)

    brain_module = importlib.import_module("app.services.prediction.brain_assessment_service")
    brain_service = brain_module.brain_assessment_service
    _time_method(brain_module, "decode_mri_image", "brain_image_decode_ms", timers)
    _time_method(brain_service, "_gradcam", "brain_gradcam_ms", timers)
    _time_method(brain_module, "_png_bytes", "brain_asset_encoding_ms", timers)
    original_tensor = brain_service._tensor

    def timed_tensor(image, size):
        started = time.perf_counter()
        try:
            return original_tensor(image, size)
        finally:
            key = "brain_classifier_preprocessing_ms" if size == 260 else "brain_segmenter_preprocessing_ms"
            _record_time(timers, key, started)

    brain_service._tensor = timed_tensor
    _time_method(classifier, "forward", "brain_classification_forward_ms", timers)
    _time_method(segmenter, "forward", "brain_segmentation_forward_ms", timers)

    manifest_path = PROJECT_ROOT / "data/manifests/brain/classification_test_clean.csv"
    if not manifest_path.is_file():
        raise RuntimeError("The local BRISC clean-test manifest is required for this smoke run.")
    sample = pd.read_csv(manifest_path).iloc[0]
    image_path = PROJECT_ROOT / "data/raw/brisc2025/kaggle_v6/brisc2025" / str(sample["relative_image_path"])
    if not image_path.is_file():
        raise RuntimeError("The selected local MRI smoke-test image is unavailable.")

    warmup_inference_ms: dict[str, float] = {}
    for module, payload in (("cardiovascular", CARDIOVASCULAR), ("diabetes", DIABETES), ("kidney", KIDNEY)):
        started = time.perf_counter()
        selected_assessment_service.assess_tabular(module, payload)
        warmup_inference_ms[module] = round((time.perf_counter() - started) * 1000, 1)
    started = time.perf_counter()
    brain_service.analyze(image_path.read_bytes())
    warmup_inference_ms["brain_classification_gradcam_segmentation"] = round((time.perf_counter() - started) * 1000, 1)

    torch = importlib.import_module("torch")
    if torch.cuda.is_available():
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()

    image_bytes = image_path.read_bytes()

    def benchmark_inference(callback) -> dict[str, float | int]:
        durations: list[float] = []
        for _ in range(5):
            if torch.cuda.is_available():
                torch.cuda.synchronize()
            started = time.perf_counter()
            callback()
            if torch.cuda.is_available():
                torch.cuda.synchronize()
            durations.append((time.perf_counter() - started) * 1000)
        return {
            "warmup_iterations": 1,
            "measured_runs": len(durations),
            "median_latency_ms": round(statistics.median(durations), 1),
            "mean_latency_ms": round(statistics.mean(durations), 1),
        }

    model_inference_latency_ms = {
        "cardiovascular": benchmark_inference(lambda: selected_assessment_service.assess_tabular("cardiovascular", CARDIOVASCULAR)),
        "diabetes": benchmark_inference(lambda: selected_assessment_service.assess_tabular("diabetes", DIABETES)),
        "kidney": benchmark_inference(lambda: selected_assessment_service.assess_tabular("kidney", KIDNEY)),
        "brain_classification_gradcam_segmentation": benchmark_inference(lambda: brain_service.analyze(image_bytes)),
    }

    with tempfile.TemporaryDirectory(prefix="mdds-phase08-") as temporary:
        temporary_path = Path(temporary)
        app = create_app({
            "TESTING": True,
            "SECRET_KEY": "phase08-isolated-smoke-key",
            "DATABASE_PATH": temporary_path / "smoke.sqlite",
            "INSTANCE_PATH": temporary_path / "instance",
            "WTF_CSRF_ENABLED": False,
        })
        _time_method(app.json, "response", "json_serialization_ms", timers)
        client = app.test_client()
        started = time.perf_counter()
        registration = client.post("/api/auth/register", json={
            "username": "phase08-smoke-user",
            "email": "phase08-smoke-user@example.test",
            "password": "synthetic-smoke-password",
        })
        _assert(registration.status_code == 201, "Synthetic account registration failed.")
        user_id = registration.json["user"]["id"]
        login = client.post("/api/auth/login", json={
            "identifier": "phase08-smoke-user@example.test",
            "password": "synthetic-smoke-password",
        })
        _assert(login.status_code == 200, "Synthetic account login failed.")
        _assert(client.patch("/api/patient/profile", json={
            "date_of_birth": "1990-01-01",
            "known_allergies": ["synthetic test value"],
            "assistant_context_consent": True,
        }).status_code == 200, "Patient profile update failed.")

        assessment_ids: list[str] = []
        timing: dict[str, float] = {}
        component_timing: dict[str, dict[str, float]] = {}
        for module, payload in (("heart", CARDIOVASCULAR), ("diabetes", DIABETES), ("kidney", KIDNEY)):
            before_components = dict(timers)
            before = time.perf_counter()
            response = client.post(f"/api/assessments/{module}", json=payload)
            timing[module] = (time.perf_counter() - before) * 1000
            component_timing[module] = {
                key: round(value - before_components.get(key, 0.0), 2)
                for key, value in timers.items()
                if value - before_components.get(key, 0.0) > 0
            }
            measured_ms = sum(component_timing[module].values())
            component_timing[module]["endpoint_total_ms"] = round(timing[module], 2)
            component_timing[module]["other_route_processing_ms"] = round(max(0.0, timing[module] - measured_ms), 2)
            _assert(response.status_code == 201, f"{module} assessment endpoint failed: {response.status_code}.")
            assessment = response.json["assessment"]
            _assert(math.isfinite(assessment["result"]["model_score"]), f"{module} score was not finite.")
            _assert(len(assessment["explanation"]["features"]) > 0, f"{module} SHAP explanation was empty.")
            assessment_ids.append(assessment["id"])

        legacy_heart_page = client.post("/heart-disease", data={
            "age_years": str(CARDIOVASCULAR["age_years"]),
            "gender": str(CARDIOVASCULAR["gender"]),
            "height": str(CARDIOVASCULAR["height"]),
            "weight": str(CARDIOVASCULAR["weight"]),
            "ap_hi": str(CARDIOVASCULAR["ap_hi"]),
            "ap_lo": str(CARDIOVASCULAR["ap_lo"]),
            "cholesterol": str(CARDIOVASCULAR["cholesterol"]),
            "gluc": str(CARDIOVASCULAR["gluc"]),
            "smoke": str(CARDIOVASCULAR["smoke"]),
            "alco": str(CARDIOVASCULAR["alco"]),
            "active": str(CARDIOVASCULAR["active"]),
        })
        _assert(legacy_heart_page.status_code == 200 and b"Cardiovascular Screening Result" in legacy_heart_page.data, "Legacy heart page did not use the selected model workflow.")
        heart_rows = db_manager.fetch_all(
            "SELECT assessment_id FROM assessments WHERE user_id = ? AND module = 'cardiovascular'",
            (user_id,),
        )
        page_assessment_id = next((row["assessment_id"] for row in heart_rows if row["assessment_id"] not in assessment_ids), None)
        _assert(page_assessment_id is not None, "Legacy heart page result was not stored as an assessment.")
        assessment_ids.append(page_assessment_id)

        before_components = dict(timers)
        before = time.perf_counter()
        with image_path.open("rb") as image_stream:
            brain_response = client.post(
                "/api/assessments/brain",
                data={"mri_image": (image_stream, "authorized-test-mri.png")},
                content_type="multipart/form-data",
            )
        timing["brain"] = (time.perf_counter() - before) * 1000
        component_timing["brain"] = {
            key: round(value - before_components.get(key, 0.0), 2)
            for key, value in timers.items()
            if value - before_components.get(key, 0.0) > 0
        }
        measured_ms = sum(component_timing["brain"].values())
        component_timing["brain"]["endpoint_total_ms"] = round(timing["brain"], 2)
        component_timing["brain"]["other_route_processing_ms"] = round(max(0.0, timing["brain"] - measured_ms), 2)
        _assert(brain_response.status_code == 201, f"Brain endpoint failed: {brain_response.status_code}.")
        brain = brain_response.json["assessment"]
        _assert(len(brain["result"]["class_scores"]) == 4, "Brain classifier did not return four class scores.")
        _assert(brain["explanation"]["status"] == "available", "Grad-CAM did not complete.")
        if brain["result"]["predicted_class"] != "no_tumor":
            _assert(brain["result"]["segmentation"]["status"] == "available", "Positive-class U-Net inference did not complete.")
            _assert(brain["result"]["segmentation"]["threshold"] == 0.3, "Segmentation threshold differs from the model manifest.")
        assessment_ids.append(brain["id"])

        history = client.get("/api/assessments?per_page=10").json["assessments"]
        dashboard = client.get("/api/patient/dashboard").json["dashboard"]
        _assert(history["total"] == 5 and dashboard["assessment_count"] == 5, "History/dashboard counts did not match.")
        original_asset = next(asset for asset in brain["assets"] if asset["asset_type"] == "original")
        image_response = client.get(original_asset["url"])
        _assert(image_response.status_code == 200 and image_response.mimetype == "image/png", "Owner could not retrieve the private MRI image.")
        image_payload = image_response.get_data()
        with Image.open(BytesIO(image_payload)) as served_image:
            _assert(served_image.size == (brain["inputs"]["image"]["width"], brain["inputs"]["image"]["height"]), "Original image dimensions changed.")
        image_response.close()
        mask_asset = next((asset for asset in brain["assets"] if asset["asset_type"] == "mask"), None)
        if mask_asset is not None:
            mask_response = client.get(mask_asset["url"])
            _assert(mask_response.status_code == 200, "Owner could not retrieve the private segmentation mask.")
            mask_payload = mask_response.get_data()
            with Image.open(BytesIO(mask_payload)) as mask_image:
                _assert(mask_image.size == (brain["inputs"]["image"]["width"], brain["inputs"]["image"]["height"]), "Segmentation mask is not aligned to the original image geometry.")
                _assert(set(np.unique(np.asarray(mask_image)).tolist()) <= {0, 255}, "Segmentation mask is not binary.")
            mask_response.close()

        report_sizes = []
        for assessment_id in assessment_ids:
            report = client.get(f"/api/assessments/{assessment_id}/report")
            _assert(report.status_code == 200 and report.data.startswith(b"%PDF-"), "An assessment PDF was invalid.")
            report_sizes.append(len(report.data))
            report.close()

        context_tool = MedicalTools(db=db_manager)
        _assert(context_tool.get_patient_context(user_id)["status"] == "available", "Consented patient context was not available.")
        _assert(len(context_tool.get_assessment_results(user_id)["results"]) == 5, "Consented assessment history was not available.")

        second_registration = client.post("/api/auth/register", json={
            "username": "phase08-other-user",
            "email": "phase08-other-user@example.test",
            "password": "synthetic-smoke-password",
        })
        _assert(second_registration.status_code == 201, "Second synthetic account registration failed.")
        client.post("/api/auth/login", json={
            "identifier": "phase08-other-user@example.test",
            "password": "synthetic-smoke-password",
        })
        _assert(client.get(original_asset["url"]).status_code == 404, "A second account accessed the first user's private image.")
        _assert(client.get(f"/api/assessments/{assessment_ids[0]}").status_code == 404, "A second account accessed another user's result.")
        _assert(client.post("/api/auth/logout").status_code == 200, "Logout failed.")
        _assert(client.get("/api/auth/me").status_code == 401, "A logged-out session remained authenticated.")
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        print({
            "result": "passed",
            "synthetic_assessments": 5,
            "legacy_heart_page": "selected CatBoost assessment persisted",
            "brain_source_label_for_smoke_only": str(sample["class_label"]),
            "brain_predicted_class": brain["result"]["predicted_class"],
            "brain_gradcam": brain["explanation"]["status"],
            "brain_segmentation": brain["result"]["segmentation"]["status"],
            "private_asset_owner_status": image_response.status_code,
            "cross_user_status": 404,
            "report_bytes": report_sizes,
            "endpoint_latency_ms": {key: round(value, 1) for key, value in timing.items()},
            "component_timing_ms": component_timing,
            "model_loading_ms": model_loading_ms,
            "model_inference_latency_ms": model_inference_latency_ms,
            "warmup_inference_ms": warmup_inference_ms,
            "brain_devices": {"classifier": str(classifier_device), "segmenter": str(segmentation_device)},
            "cuda_peak_allocated_bytes": int(torch.cuda.max_memory_allocated()) if torch.cuda.is_available() else None,
            "total_seconds": round(time.perf_counter() - started, 1),
        })


if __name__ == "__main__":
    main()
