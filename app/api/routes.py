"""Same-origin, session-authenticated API for the Phase 08 patient workspace."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, abort, current_app, jsonify, request, send_file, session, url_for
from flask_wtf.csrf import CSRFError, generate_csrf

from app.core.managers.database_manager import db_manager
from app.core.managers.selected_model_manager import selected_model_manager
from app.models.user.user import User
from app.services.authentication.auth_service import auth_service
from app.services.patient_workspace_service import patient_workspace_service
from app.services.prediction.brain_assessment_service import MRIInputError, brain_assessment_service
from app.services.prediction.selected_assessment_service import selected_assessment_service
from app.services.report.report_service import report_service


logger = logging.getLogger(__name__)
api_bp = Blueprint("api", __name__)


@api_bp.app_errorhandler(CSRFError)
def api_csrf_error(error):
    if request.path.startswith("/api/"):
        return jsonify({"error": {"code": "csrf_failed", "message": "A valid CSRF token is required."}}), 400
    return error.description, 400


def _current_user_id() -> int | None:
    raw = session.get("user_id")
    if isinstance(raw, bool):
        return None
    try:
        user_id = int(raw)
    except (TypeError, ValueError):
        return None
    row = db_manager.fetch_one("SELECT id FROM users WHERE id = ? AND is_active = 1", (user_id,))
    return int(row["id"]) if row is not None else None


def _json_object() -> dict | None:
    if not request.is_json:
        return None
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else None


def _assessment_payload(item: dict) -> dict:
    result = dict(item)
    result["assets"] = [
        {
            **asset,
            "url": url_for("api.assessment_asset", assessment_id=result["id"], asset_type=asset["asset_type"]),
        }
        for asset in item.get("assets", [])
    ]
    return result


def _error(code: str, message: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status


@api_bp.get("/api/auth/csrf-token")
def csrf_token():
    return jsonify({"csrf_token": generate_csrf()})


@api_bp.get("/api/auth/me")
def auth_me():
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    row = db_manager.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    return jsonify({"status": "success", "user": User.from_row(row).to_dict()})


@api_bp.post("/api/auth/register")
def auth_register():
    body = _json_object()
    if body is None or set(body) - {"username", "email", "password"}:
        return _error("invalid_request", "Send username, email, and password as JSON.", 400)
    username = body.get("username")
    email = body.get("email")
    password = body.get("password")
    if not all(isinstance(value, str) for value in (username, email, password)):
        return _error("invalid_request", "Username, email, and password must be strings.", 400)
    if len(username.strip()) > 80 or len(email.strip()) > 254 or len(password) > 1024:
        return _error("invalid_request", "One or more registration fields exceed their length limit.", 400)
    try:
        success, message = auth_service.register(username, email, password)
    except Exception:
        logger.info("JSON registration failed; details omitted.")
        return _error("registration_failed", "Registration could not be completed.", 409)
    if not success:
        return _error("registration_rejected", message, 409)
    row = db_manager.fetch_one("SELECT * FROM users WHERE email = ?", (email.strip().lower(),))
    return jsonify({"status": "success", "user": User.from_row(row).to_dict()}), 201


@api_bp.post("/api/auth/login")
def auth_login():
    body = _json_object()
    if body is None or set(body) - {"identifier", "password"}:
        return _error("invalid_request", "Send identifier and password as JSON.", 400)
    identifier, password = body.get("identifier"), body.get("password")
    if not isinstance(identifier, str) or not isinstance(password, str) or not identifier.strip() or not password:
        return _error("invalid_request", "Identifier and password are required.", 400)
    success, result = auth_service.login(identifier, password)
    if not success:
        return _error("invalid_credentials", "Invalid credentials.", 401)
    session.clear()
    session["user_id"] = result.id
    session["username"] = result.username
    return jsonify({"status": "success", "user": result.to_dict()})


@api_bp.post("/api/auth/logout")
def auth_logout():
    session.clear()
    return jsonify({"status": "success"})


@api_bp.get("/api/patient/profile")
def patient_profile_get():
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    return jsonify({"status": "success", "profile": patient_workspace_service.get_profile(user_id)})


@api_bp.patch("/api/patient/profile")
def patient_profile_patch():
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    body = _json_object()
    if body is None:
        return _error("invalid_request", "Send a JSON object.", 400)
    try:
        profile = patient_workspace_service.update_profile(user_id, body)
    except ValueError as error:
        return _error("validation_error", str(error), 400)
    if profile is None:
        return _error("not_found", "Patient account was not found.", 404)
    return jsonify({"status": "success", "profile": profile})


@api_bp.delete("/api/patient/profile")
def patient_profile_delete():
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    patient_workspace_service.clear_profile(user_id)
    return jsonify({"status": "success", "profile": patient_workspace_service.get_profile(user_id)})


@api_bp.delete("/api/patient/chat-history")
def patient_chat_history_delete():
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    db_manager.execute("DELETE FROM chat_logs WHERE user_id = ?", (user_id,))
    return jsonify({"status": "success"})


@api_bp.get("/api/patient/dashboard")
def patient_dashboard():
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    dashboard = patient_workspace_service.dashboard(user_id)
    if dashboard is None:
        return _error("not_found", "Patient account was not found.", 404)
    return jsonify({"status": "success", "dashboard": dashboard})


@api_bp.get("/api/assessment-schemas")
def assessment_schemas():
    try:
        schemas = selected_assessment_service.input_schema()
    except Exception:
        return _error("schema_unavailable", "Assessment input requirements are unavailable.", 503)
    schemas["brain"] = {
        "field": "mri_image",
        "input_type": "multipart file",
        "required": True,
        "accepted_formats": ["PNG", "JPEG", "BMP"],
        "maximum_bytes": 7 * 1024 * 1024,
        "minimum_dimensions": [32, 32],
        "maximum_pixels": 25_000_000,
        "class_mapping": selected_model_manager.model_metadata("brain_efficientnet_b2")["output_schema"]["classes"],
        "preprocessing": {
            "classifier": {"width": 260, "height": 260, "color_mode": "RGB", "normalization": "ImageNet mean/std"},
            "segmentation": {"width": 256, "height": 256, "color_mode": "RGB", "normalization": "ImageNet mean/std", "threshold": selected_model_manager.model_metadata("brain_unet_resnet34")["threshold_calibration_metadata"]["threshold"]},
        },
        "help": "A 2D MRI-like image. DICOM, CT, screenshots, and other MRI domains are not validated.",
    }
    return jsonify({"status": "success", "schemas": schemas})


def _submit_tabular(module: str):
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    body = _json_object()
    if body is None:
        return _error("invalid_request", "Send a JSON object.", 400)
    try:
        inference = selected_assessment_service.assess_tabular(module, body)
        inference["id"] = str(uuid4())
        inference["result"]["next_steps"] = inference.get("next_steps", [])
        stored = patient_workspace_service.create_assessment(user_id, inference)
    except ValueError as error:
        return _error("validation_error", str(error), 400)
    except RuntimeError:
        return _error("model_unavailable", "The selected assessment model is unavailable.", 503)
    except Exception as error:
        logger.error("Assessment failed; module=%s error_type=%s", module, type(error).__name__)
        return _error("assessment_failed", "The assessment could not be completed.", 500)
    return jsonify({"status": "success", "assessment": _assessment_payload(stored)}), 201


@api_bp.post("/api/assessments/heart")
def assessment_heart():
    return _submit_tabular("cardiovascular")


@api_bp.post("/api/assessments/diabetes")
def assessment_diabetes():
    return _submit_tabular("diabetes")


@api_bp.post("/api/assessments/kidney")
def assessment_kidney():
    return _submit_tabular("kidney")


@api_bp.post("/api/assessments/brain")
def assessment_brain():
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    uploaded = request.files.get("mri_image") or request.files.get("image")
    if uploaded is None:
        return _error("validation_error", "An MRI image file is required in `mri_image`.", 400)
    image_bytes = uploaded.read(7 * 1024 * 1024 + 1)
    try:
        analysis = brain_assessment_service.analyze(image_bytes)
    except MRIInputError as error:
        return jsonify({"error": {"code": "unsupported_upload", "message": str(error), "state": error.state}}), 415
    except ValueError as error:
        return _error("unsupported_upload", str(error), 415)
    except RuntimeError:
        return _error("model_unavailable", "The brain classifier is unavailable.", 503)
    except Exception as error:
        logger.error("Brain analysis failed; error_type=%s", type(error).__name__)
        return _error("assessment_failed", "The MRI assessment could not be completed.", 500)

    assessment_id = str(uuid4())
    assets = analysis.pop("assets")
    instance_root = Path(current_app.instance_path).resolve()
    private_root = instance_root / "uploads" / "medical"
    assessment_dir = private_root / str(user_id) / assessment_id
    filenames = {
        "original": "original.png",
        "gradcam": "gradcam.png",
        "gradcam_overlay": "gradcam-overlay.png",
        "mask": "segmentation-mask.png",
        "segmentation_overlay": "segmentation-overlay.png",
    }
    asset_rows = []
    try:
        assessment_dir.mkdir(parents=True, exist_ok=False)
        for asset_type, payload in assets.items():
            if asset_type not in filenames:
                raise ValueError("Unexpected private image asset.")
            path = assessment_dir / filenames[asset_type]
            path.write_bytes(payload)
            from PIL import Image
            with Image.open(path) as generated:
                width, height = generated.size
            asset_rows.append({
                "asset_type": asset_type,
                "relative_path": path.relative_to(private_root).as_posix(),
                "mime_type": "image/png",
                "width": width,
                "height": height,
            })
        analysis["id"] = assessment_id
        analysis["module"] = "brain"
        analysis["inputs"] = {"image": analysis["image"]}
        analysis["result"]["segmentation"] = analysis["segmentation"]
        analysis["result"]["image"] = analysis["image"]
        analysis["result"]["next_steps"] = analysis.get("next_steps", [])
        analysis["limitations"].extend(analysis.get("partial_errors", []))
        analysis["explanation"]["assets"] = [asset["asset_type"] for asset in asset_rows if asset["asset_type"].startswith("gradcam")]
        stored = patient_workspace_service.create_assessment(user_id, analysis, asset_rows)
    except Exception as error:
        if assessment_dir.exists():
            shutil.rmtree(assessment_dir, ignore_errors=True)
        logger.error("MRI result persistence failed; error_type=%s", type(error).__name__)
        return _error("persistence_failed", "The MRI result could not be saved securely.", 500)
    return jsonify({"status": "success", "assessment": _assessment_payload(stored)}), 201


@api_bp.get("/api/assessments")
def assessments_list():
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    module = request.args.get("module")
    if module == "heart":
        module = "cardiovascular"
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "20"))
        result = patient_workspace_service.list_assessments(user_id, module, page, per_page)
    except (ValueError, TypeError):
        return _error("validation_error", "Invalid assessment filter or pagination value.", 400)
    result["items"] = [_assessment_payload(item) for item in result["items"]]
    return jsonify({"status": "success", "assessments": result})


@api_bp.get("/api/assessments/<assessment_id>")
def assessment_detail(assessment_id: str):
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    item = patient_workspace_service.get_assessment(user_id, assessment_id)
    if item is None:
        return _error("not_found", "Assessment was not found.", 404)
    return jsonify({"status": "success", "assessment": _assessment_payload(item)})


@api_bp.delete("/api/assessments/<assessment_id>")
def assessment_delete(assessment_id: str):
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    if not patient_workspace_service.delete_assessment(user_id, assessment_id):
        return _error("not_found", "Assessment was not found.", 404)
    return jsonify({"status": "success"})


@api_bp.get("/api/assessments/<assessment_id>/assets/<asset_type>")
def assessment_asset(assessment_id: str, asset_type: str):
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    asset = patient_workspace_service.get_asset(user_id, assessment_id, asset_type)
    if asset is None:
        abort(404)
    path, mimetype = asset
    response = send_file(path, mimetype=mimetype, as_attachment=False, conditional=True, max_age=0)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@api_bp.get("/api/assessments/<assessment_id>/report")
def assessment_report(assessment_id: str):
    user_id = _current_user_id()
    if user_id is None:
        return _error("unauthorized", "Authentication required.", 401)
    assessment = patient_workspace_service.get_assessment(user_id, assessment_id)
    if assessment is None:
        return _error("not_found", "Assessment was not found.", 404)
    asset_paths = {}
    for asset in assessment.get("assets", []):
        found = patient_workspace_service.get_asset(user_id, assessment_id, asset["asset_type"])
        if found:
            asset_paths[asset["asset_type"]] = found[0]
    try:
        pdf = report_service.generate_assessment_report(assessment, asset_paths)
    except Exception as error:
        logger.error("Assessment report failed; error_type=%s", type(error).__name__)
        return _error("report_unavailable", "The assessment report could not be generated.", 500)
    return send_file(pdf, mimetype="application/pdf", as_attachment=True, download_name=f"mdds-assessment-{assessment_id}.pdf")
