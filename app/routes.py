from app.services.user_settings.user_settings_service import user_settings_service
from app.services.prediction.prediction_service import prediction_service
from app.services.authentication.auth_service import auth_service
from app.services.chatbot.medical_agent import medical_agent
from app.services.chatbot.response_schema import AssistantRequest
from app.services.report.report_service import report_service
from app.services.patient_workspace_service import patient_workspace_service
from app.services.prediction.selected_assessment_service import selected_assessment_service
from app.core.managers.database_manager import db_manager
from app.core.managers.selected_model_manager import selected_model_manager
from werkzeug.utils import secure_filename
from app.models.user.user import User
from flask import current_app, send_file, send_from_directory
from flask_wtf.csrf import generate_csrf
from pydantic import ValidationError
from pathlib import Path
from uuid import uuid4
import os
import re
from PIL import Image
from flask import (
    Blueprint,
    abort,
    jsonify,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
)
from werkzeug.exceptions import RequestEntityTooLarge

# Blueprint for main/public routes
main_bp = Blueprint("main", __name__)


@main_bp.app_errorhandler(RequestEntityTooLarge)
def request_too_large(_error):
    message = "The request exceeds the 8 MB upload limit."
    if request.path.startswith("/api/"):
        return jsonify({"error": {"code": "payload_too_large", "message": message}}), 413
    return message, 413


@main_bp.before_app_request
def block_public_brain_uploads():
    if request.endpoint == "static":
        filename = request.view_args.get("filename", "") if request.view_args else ""
        if filename.replace("\\", "/").startswith("uploads/brain/"):
            abort(404)


# -------------------------------------------------------------------
# Upload configuration for brain MRI images
# -------------------------------------------------------------------
# Upload directory: app/ui/static/uploads/brain
# Flask static_folder is set to "ui/static", so url_for("static", filename="uploads/brain/...")
# will look for files in app/ui/static/uploads/brain/
# routes.py is in app/, so Path(__file__).parent is app/
BASE_DIR = Path(__file__).parent  # app/
PROJECT_ROOT = BASE_DIR.parent
BRAIN_UPLOAD_DIR = PROJECT_ROOT / "instance" / "uploads" / "brain"

# Allowed MRI image extensions
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp"}


def _remove_session_brain_upload() -> None:
    upload = session.get("brain_upload")
    filename = upload.get("filename") if isinstance(upload, dict) else None
    if (
        isinstance(filename, str)
        and re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|jpeg|bmp)", filename)
        and upload.get("user_id") == session.get("user_id")
    ):
        try:
            (BRAIN_UPLOAD_DIR / filename).unlink(missing_ok=True)
        except OSError:
            pass
    session.pop("brain_upload", None)


@main_bp.route("/")
def welcome():
    react_build = Path(current_app.config.get("REACT_BUILD_DIR", PROJECT_ROOT / "app" / "ui" / "react_dist"))
    if (react_build / "index.html").is_file():
        return redirect("/app/")
    return render_template("welcome.html")


@main_bp.get("/app")
def react_app_root():
    return redirect("/app/")


@main_bp.get("/app/")
@main_bp.get("/app/<path:filename>")
def react_app(filename=""):
    """Serve the built React application without shadowing legacy Flask routes."""
    build_dir = Path(current_app.config.get("REACT_BUILD_DIR", PROJECT_ROOT / "app" / "ui" / "react_dist")).resolve()
    index_file = build_dir / "index.html"
    if not index_file.is_file():
        abort(404)
    if filename:
        requested = (build_dir / filename).resolve()
        try:
            requested.relative_to(build_dir)
        except ValueError:
            abort(404)
        if requested.is_file():
            return send_from_directory(build_dir, filename)
    return send_from_directory(build_dir, "index.html")


@main_bp.get("/api/health")
def api_health():
    return jsonify({"status": "ok"})


@main_bp.get("/api/ready")
def api_ready():
    try:
        db_manager.fetch_one("SELECT 1")
        database_status = "ready"
    except Exception:
        database_status = "unavailable"

    selected_models = selected_model_manager.readiness()
    assistant_status = "configured_unverified" if os.getenv("GROQ_API_KEY") else "unavailable"
    ready = database_status == "ready" and all(value == "ready" for value in selected_models.values())
    return jsonify({
        "status": "ready" if ready else "degraded",
        "flask": "ready",
        "database": database_status,
        "models": selected_models,
        "medical_assistant": assistant_status,
        "medical_assistant_live_verified": False,
    }), (200 if ready else 503)


@main_bp.route("/register", methods = ["GET", "POST"])  # Registration page.
def register():
    # GET: show the form
    if request.method == "POST":  # POST: process the form and create new user.
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        # Basic validation
        if not username or not email or not password:
            flash("All fields are required.", "error")
            return redirect(url_for("main.register"))

        # Email format validation
        if "@" not in email or "." not in email.split("@")[-1]:
            flash("Please enter a valid email address.", "error")
            return redirect(url_for("main.register"))

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("main.register"))

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "error")
            return redirect(url_for("main.register"))

        try:
            success, message = auth_service.register(username, email, password)
            if success:
                flash(message, "success")
                return redirect(url_for("main.login"))
            else:
                flash(message, "error")
                return redirect(url_for("main.register"))
        except Exception as e:
            print(f"[ERROR] Register route: Unexpected error: {e}")
            flash("Registration failed. Please try again later.", "error")
            return redirect(url_for("main.register"))

    # GET request
    return render_template("register.html")


@main_bp.route("/login", methods = ["GET", "POST"])  # Login page
def login():
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please fill in all fields.", "error")
            return redirect(url_for("main.login"))

        success, result = auth_service.login(identifier, password)
        if not success:
            flash(result, "error")  # result is an error message
            return redirect(url_for("main.login"))

        user = result  # result is a User instance
        # Save minimal info in session
        _remove_session_brain_upload()
        session.clear()
        session["user_id"] = user.id
        session["username"] = user.username

        flash(f"Welcome, {user.username}!", "success")
        return redirect(url_for("main.dashboard"))

    # GET request
    return render_template("login.html")


@main_bp.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        flash("Please log in to access the dashboard.", "error")
        return redirect(url_for("main.login"))

    username = session.get("username")
    return render_template("dashboard.html", username=username)


@main_bp.route("/heart-disease", methods = ["GET", "POST"])
def heart_disease():
    user_id = _active_session_user_id()
    if user_id is None:
        flash("Please log in to access heart disease detection.", "error")
        return redirect(url_for("main.login"))

    result = None
    if request.method == "POST":
        expected_fields = {
            "age_years", "gender", "height", "weight", "ap_hi", "ap_lo",
            "cholesterol", "gluc", "smoke", "alco", "active",
        }
        form_data = {name: request.form.get(name, "") for name in expected_fields}
        try:
            assessment = selected_assessment_service.assess_tabular("cardiovascular", form_data)
            assessment["id"] = str(uuid4())
            assessment["result"]["next_steps"] = assessment.get("next_steps", [])
            stored = patient_workspace_service.create_assessment(user_id, assessment)
            result = {
                "classification": stored["result"]["classification"],
                "model_score": stored["result"]["model_score"],
                "decision_threshold": stored["result"]["decision_threshold"],
                "next_steps": stored["result"]["next_steps"],
                "report_url": url_for("api.assessment_report", assessment_id=stored["id"]),
            }
            flash("Cardiovascular screening completed. This is not a diagnosis.", "success")
        except ValueError as error:
            flash(str(error), "error")
        except RuntimeError:
            flash("The selected cardiovascular screening model is unavailable.", "error")
        except Exception:
            flash("Cardiovascular screening could not be completed.", "error")

    return render_template("heart_disease.html", result=result)

# Removed custom route - now using static folder with url_for("static", ...)

@main_bp.route("/brain-tumor", methods = ["GET", "POST"])
def brain_tumor():  # Brain tumor detection page
    if "user_id" not in session:
        flash("Please log in to access brain tumor detection.", "error")
        return redirect(url_for("main.login"))

    result = None

    if request.method == "POST":
        file = request.files.get("mri_image")

        # Validate file was uploaded
        if not file:
            flash("Please select an MRI image to upload.", "error")
            return redirect(url_for("main.brain_tumor"))

        # Validate filename is not empty
        if file.filename == "" or not file.filename:
            flash("Please select a valid image file.", "error")
            return redirect(url_for("main.brain_tumor"))

        # Secure the filename
        filename = secure_filename(file.filename)
        if not filename:
            flash("Invalid filename. Please select a valid image file.", "error")
            return redirect(url_for("main.brain_tumor"))

        ext = Path(filename).suffix.lower()

        # Validate file extension
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            flash(
                "Unsupported file type. Please upload a PNG, JPG, JPEG, or BMP image.",
                "error",
            )
            return redirect(url_for("main.brain_tumor"))

        expected_formats = {
            ".png": "PNG",
            ".jpg": "JPEG",
            ".jpeg": "JPEG",
            ".bmp": "BMP",
        }
        try:
            with Image.open(file.stream) as uploaded_image:
                image_format = uploaded_image.format
                uploaded_image.verify()
            if image_format != expected_formats[ext]:
                raise ValueError("The file content does not match its extension.")
        except (OSError, ValueError, Image.DecompressionBombError):
            flash("The uploaded file is not a valid supported image.", "error")
            return redirect(url_for("main.brain_tumor"))

        _remove_session_brain_upload()
        file.stream.seek(0)
        filename = f"{uuid4().hex}{ext}"
        save_path = BRAIN_UPLOAD_DIR / filename

        # Save the file
        try:
            BRAIN_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            file.save(save_path)
        except Exception as e:
            print(f"[ERROR] Failed to save uploaded MRI: {type(e).__name__}")
            flash("There was a problem saving the uploaded image. Please try again.", "error")
            return redirect(url_for("main.brain_tumor"))

        user_id = session.get("user_id")

        # Run prediction
        try:
            # Pass string path to prediction service
            result = prediction_service.predict_brain_tumor(str(save_path), user_id)
            if result:
                session["brain_upload"] = {
                    "filename": filename,
                    "user_id": user_id,
                }
                image_url = url_for("main.brain_image", filename=filename)
                result["image_url"] = image_url
            flash(
                "Brain tumor prediction completed "
                "(educational only, not a real medical diagnosis).",
                "success",
            )
        except RuntimeError as e:
            # RuntimeError messages are user-friendly
            save_path.unlink(missing_ok=True)
            flash(str(e), "error")
            result = None
        except Exception as e:
            save_path.unlink(missing_ok=True)
            print(f"[ERROR] Brain tumor prediction failed: {type(e).__name__}")
            flash("Brain tumor prediction failed. Please try again later.", "error")
            result = None

    return render_template("brain_tumor.html", result = result)


@main_bp.get("/brain-image/<filename>")
def brain_image(filename: str):
    user_id = session.get("user_id")
    upload = session.get("brain_upload")
    if (
        user_id is None
        or not isinstance(upload, dict)
        or upload.get("user_id") != user_id
        or upload.get("filename") != filename
        or secure_filename(filename) != filename
    ):
        abort(404)
    return send_from_directory(
        BRAIN_UPLOAD_DIR,
        filename,
        conditional=True,
        max_age=0,
    )

def _active_session_user_id() -> int | None:
    """Resolve only an active account ID from the trusted Flask session."""
    raw_user_id = session.get("user_id")
    if isinstance(raw_user_id, bool):
        return None
    try:
        user_id = int(raw_user_id)
    except (TypeError, ValueError):
        return None
    row = db_manager.fetch_one("SELECT id FROM users WHERE id = ? AND is_active = 1", (user_id,))
    return int(row["id"]) if row is not None else None


def _assistant_api_error(code: str, message: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status


@main_bp.get("/api/assistant/csrf-token")
def assistant_csrf_token():
    """Issue a same-origin CSRF token for API clients using Flask sessions."""
    return jsonify({"csrf_token": generate_csrf()})


@main_bp.post("/api/assistant/chat")
def assistant_chat_api():
    """Authenticated structured medical-assistant endpoint for future clients."""
    user_id = _active_session_user_id()
    if user_id is None:
        return _assistant_api_error("unauthorized", "Authentication required.", 401)
    if not request.is_json:
        return _assistant_api_error("unsupported_media_type", "Send a JSON request body.", 415)
    body = request.get_json(silent=True)
    try:
        assistant_request = AssistantRequest.model_validate(body)
    except ValidationError as error:
        field = error.errors(include_input=False)[0]["loc"][:1]
        messages = {
            ("message",): "Enter a question between 1 and 4,000 characters.",
            ("assessment_id",): "The selected assessment reference is invalid.",
            ("conversation_history",): "The recent conversation could not be read.",
        }
        return _assistant_api_error(
            "invalid_request", messages.get(field, "The assistant request is invalid."), 400
        )

    response = medical_agent.respond(
        user_id,
        assistant_request.message,
        use_patient_context=(
            assistant_request.use_patient_context
            if "use_patient_context" in assistant_request.model_fields_set else True
        ),
        assessment_id=assistant_request.assessment_id,
        conversation_history=assistant_request.conversation_history,
    )
    payload = response.model_dump(mode="json")
    if response.status == "service_unavailable":
        if any("rate-limit" in item.lower() for item in response.limitations):
            return jsonify(payload), 429
        return jsonify(payload), 503
    return jsonify(payload), 200


@main_bp.route("/chatbot", methods = ["GET", "POST"])
def chatbot():  # AI Doctor Chatbot page

    user_id = _active_session_user_id()
    if user_id is None:
        flash("Please log in to access the AI doctor chatbot.", "error")
        return redirect(url_for("main.login"))

    user_message = None
    assistant_reply = None
    assistant_response = None
    # Get mode from query parameter (GET) or form (POST), default to "chat"
    mode = request.args.get("mode") or request.form.get("mode", "chat")
    if mode not in ["chat", "symptoms"]:
        mode = "chat"  # Sanitize mode value

    if request.method == "POST":
        # Get mode from form or default to chat
        mode = request.form.get("mode", "chat")
        if mode not in ["chat", "symptoms"]:
            mode = "chat"  # Sanitize mode value
        
        user_message = request.form.get("message", "").strip()

        if not user_message:
            flash("Please type a message before sending.", "error")
            return redirect(url_for("main.chatbot", mode=mode))

        assistant_response = medical_agent.respond(
            user_id,
            user_message,
            use_patient_context=request.form.get("use_patient_context") == "on",
        )
        assistant_reply = assistant_response.summary

    return render_template(
        "chatbot.html",
        user_message = user_message,
        assistant_reply = assistant_reply,
        assistant_response = assistant_response,
        mode = mode,
    )

@main_bp.route("/settings", methods=["GET"])
def settings():
    """
    Settings & Profile page:
    - Shows profile info
    - Links/forms for password change, history clear, delete account
    """
    if "user_id" not in session:
        flash("Please log in to access settings.", "error")
        return redirect(url_for("main.login"))

    user_id = session.get("user_id")
    profile = user_settings_service.get_profile(user_id)

    if profile is None:
        flash("User not found.", "error")
        return redirect(url_for("main.dashboard"))

    return render_template("settings.html", profile=profile)

@main_bp.route("/settings/change-password", methods=["POST"])
def change_password():
    if "user_id" not in session:
        flash("Please log in to access settings.", "error")
        return redirect(url_for("main.login"))

    user_id = session.get("user_id")
    old_password = request.form.get("old_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    success, message = user_settings_service.change_password(
        user_id,
        old_password,
        new_password,
        confirm_password,
    )

    flash(message, "success" if success else "error")
    return redirect(url_for("main.settings"))

@main_bp.route("/settings/clear-history", methods=["POST"])
def clear_history():
    if "user_id" not in session:
        flash("Please log in to access settings.", "error")
        return redirect(url_for("main.login"))

    user_id = session.get("user_id")

    success, message = user_settings_service.clear_prediction_history(user_id)
    flash(message, "success" if success else "error")
    return redirect(url_for("main.settings"))

@main_bp.route("/settings/delete-account", methods=["POST"])
def delete_account():
    if "user_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("main.login"))

    user_id = session.get("user_id")
    success, message = user_settings_service.delete_account(user_id)
    _remove_session_brain_upload()
    session.clear()

    flash(message, "success" if success else "error")
    return redirect(url_for("main.welcome"))

@main_bp.route("/reports/heart/<int:log_id>")
def heart_report(log_id: int):
    """
    Download a PDF report for a heart-disease prediction.
    """
    if "user_id" not in session:
        flash("Please log in to access reports.", "error")
        return redirect(url_for("main.login"))

    # Validate log_id
    if not log_id or log_id <= 0:
        flash("Invalid report ID.", "error")
        return redirect(url_for("main.dashboard"))

    user_id = session.get("user_id")

    try:
        # Get the prediction log and make sure it belongs to this user
        log = report_service.get_prediction_for_user(
            log_id,
            user_id,
            model_type="heart_disease",
        )
        if log is None:
            flash("Heart prediction log not found.", "error")
            return redirect(url_for("main.dashboard"))

        # Load user object
        row = db_manager.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
        if row is None:
            flash("User not found.", "error")
            return redirect(url_for("main.dashboard"))

        user = User.from_row(row)

        # Generate PDF
        try:
            pdf_buffer = report_service.generate_heart_report(user, log)
        except Exception as e:
            print(f"[ERROR] Heart report PDF generation failed: {type(e).__name__}: {e}")
            import traceback
            print(f"[ERROR] Traceback: {traceback.format_exc()}")
            flash("Could not generate PDF report. Please try again later.", "error")
            return redirect(url_for("main.dashboard"))

        filename = f"heart_report_{log.get('id')}.pdf"
        return send_file(
            pdf_buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )
    except Exception as e:
        print(f"[ERROR] Heart report route: Unexpected error: {type(e).__name__}: {e}")
        flash("An error occurred while generating the report. Please try again later.", "error")
        return redirect(url_for("main.dashboard"))

@main_bp.route("/reports/brain/<int:log_id>")
def brain_report(log_id: int):
    """
    Download a PDF report for a brain-tumor prediction.
    """
    if "user_id" not in session:
        flash("Please log in to access reports.", "error")
        return redirect(url_for("main.login"))

    # Validate log_id
    if not log_id or log_id <= 0:
        flash("Invalid report ID.", "error")
        return redirect(url_for("main.dashboard"))

    user_id = session.get("user_id")

    try:
        # Get the prediction log and make sure it belongs to this user
        log = report_service.get_prediction_for_user(
            log_id,
            user_id,
            model_type="brain_tumor_multiclass",
        )
        if log is None:
            flash("Brain prediction log not found.", "error")
            return redirect(url_for("main.dashboard"))

        # Load user object
        row = db_manager.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
        if row is None:
            flash("User not found.", "error")
            return redirect(url_for("main.dashboard"))

        user = User.from_row(row)

        # Generate PDF
        try:
            pdf_buffer = report_service.generate_brain_report(user, log)
        except Exception as e:
            print(f"[ERROR] Brain report PDF generation failed: {type(e).__name__}: {e}")
            import traceback
            print(f"[ERROR] Traceback: {traceback.format_exc()}")
            flash("Could not generate PDF report. Please try again later.", "error")
            return redirect(url_for("main.dashboard"))

        filename = f"brain_report_{log.get('id')}.pdf"
        return send_file(
            pdf_buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )
    except Exception as e:
        print(f"[ERROR] Brain report route: Unexpected error: {type(e).__name__}: {e}")
        flash("An error occurred while generating the report. Please try again later.", "error")
        return redirect(url_for("main.dashboard"))
    
@main_bp.route("/logout", methods=["POST"])
def logout():
    _remove_session_brain_upload()
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("main.welcome"))
