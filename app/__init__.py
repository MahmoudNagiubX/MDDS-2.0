import logging
import os
import secrets
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_wtf.csrf import CSRFProtect
from markupsafe import Markup, escape
from werkzeug.middleware.proxy_fix import ProxyFix

from .core.managers.database_manager import db_manager
from .core.rate_limit import SlidingWindowLimiter
from .api.routes import api_bp
from .routes import main_bp


PROJECT_ROOT = Path(__file__).resolve().parent.parent
csrf = CSRFProtect()
AUTH_PATHS = {"/api/auth/login", "/api/auth/register", "/login", "/register"}


def _limit_auth_attempts(app: Flask) -> None:
    limiter = SlidingWindowLimiter(max_attempts=app.config["AUTH_ATTEMPTS_PER_MINUTE"])

    @app.before_request
    def reject_excess_auth_attempts():
        if request.method != "POST" or request.path not in AUTH_PATHS:
            return None
        if limiter.allow(request.remote_addr or "unknown"):
            return None
        message = "Too many attempts. Wait a minute, then try again."
        if request.path.startswith("/api/"):
            return jsonify({"error": {"code": "rate_limited", "message": message}}), 429
        return message, 429


def nl2br(value: str | None) -> Markup:
    """Convert newlines to HTML breaks for the chatbot template."""
    if value is None:
        return Markup("")
    text = str(value).replace("<br />", "\n").replace("<br/>", "\n").replace("<br>", "\n")
    lines = text.replace("**", "").split("\n")
    return Markup("<br>\n").join(escape(line) for line in lines)


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    instance_path = Path((test_config or {}).get("INSTANCE_PATH", PROJECT_ROOT / "instance")).expanduser().resolve()

    app = Flask(
        __name__,
        template_folder="ui/pages",
        static_folder="ui/static",
        instance_path=str(instance_path),
    )

    secret_key = (test_config or {}).get("SECRET_KEY") or os.getenv("SECRET_KEY")
    if not secret_key:
        secret_key = secrets.token_urlsafe(32)
        logging.warning(
            "SECRET_KEY is unset; using a temporary key. Configure SECRET_KEY "
            "in the local environment for sessions that survive restarts."
        )

    app.config.update(
        SECRET_KEY=secret_key,
        DATABASE_PATH=os.getenv("DATABASE_PATH", str(PROJECT_ROOT / "instance" / "app.db")),
        MAX_CONTENT_LENGTH=8 * 1024 * 1024,
        WTF_CSRF_ENABLED=True,
        WTF_CSRF_CHECK_DEFAULT=True,
        WTF_CSRF_METHODS=["POST", "PUT", "PATCH", "DELETE"],
        WTF_CSRF_TIME_LIMIT=3600,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "").lower() == "true",
        AUTH_ATTEMPTS_PER_MINUTE=int(os.getenv("AUTH_ATTEMPTS_PER_MINUTE", "10")),
        REACT_BUILD_DIR=str(PROJECT_ROOT / "app" / "ui" / "react_dist"),
    )
    if test_config:
        app.config.update(test_config)

    database_path = Path(app.config["DATABASE_PATH"]).expanduser()
    if not database_path.is_absolute():
        database_path = PROJECT_ROOT / database_path
    db_manager.db_path = database_path

    if os.getenv("TRUST_PROXY", "").lower() == "true":
        # Behind one reverse proxy, use its forwarded client address and scheme.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    _limit_auth_attempts(app)
    csrf.init_app(app)
    app.jinja_env.filters["nl2br"] = nl2br
    db_manager.init_db()
    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp)
    return app
