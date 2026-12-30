from __future__ import annotations

import logging
import os

from pathlib import Path

from dotenv import load_dotenv


# ---------------------------
# Local environment
# ---------------------------

if __name__ == "__main__":

    root = Path(__file__).resolve().parent

    local_env = root / ".env.local"

    if local_env.is_file():

        load_dotenv(local_env)

    else:

        load_dotenv(root / ".env")


from flask import (
    Flask,
    abort,
    jsonify,
    redirect,
    request,
    session,
    url_for,
)

from sqlalchemy import text

from werkzeug.exceptions import HTTPException

from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config, validate_config

from extensions import (
    db,
    migrate,
    csrf,
    limiter,
    login_manager,
    init_redis,
    init_celery,
    get_redis,
)


# ---------------------------
# Application blueprints
# ---------------------------

from routes.dashboard import dashboard_bp

from routes.domains import domains_bp

from routes.api_keys import api_keys_bp

from routes.emails import emails_bp

from routes.email_api import email_api_bp

from routes.history import history_bp

from routes.templates import templates_bp

from routes.template_api import template_api_bp

from routes.contacts import contacts_bp

from routes.contact_lists import contact_lists_bp

from routes.contact_api import contact_api_bp

from routes.statistics import statistics_bp

from routes.statistics_api import statistics_api_bp

from routes.settings import settings_bp


# ---------------------------
# Register extensions
# ---------------------------

def register_extensions(app: Flask) -> None:

    csrf.init_app(app)

    limiter.init_app(app)

    login_manager.init_app(app)

    # ---------------------------
    # Preview mode
    # ---------------------------

    if app.config["PREVIEW_ONLY"]:

        return

    # ---------------------------
    # Database
    # ---------------------------

    db.init_app(app)

    import models

    migrate.init_app(
        app,
        db,
    )

    # ---------------------------
    # Redis and Celery
    # ---------------------------

    init_redis(app)

    init_celery(app)


# ---------------------------
# Register blueprints
# ---------------------------

def register_blueprints(app: Flask) -> None:

    app.register_blueprint(dashboard_bp)

    app.register_blueprint(emails_bp)

    app.register_blueprint(email_api_bp)

    app.register_blueprint(history_bp)

    app.register_blueprint(templates_bp)

    app.register_blueprint(template_api_bp)

    app.register_blueprint(contacts_bp)

    app.register_blueprint(contact_lists_bp)

    app.register_blueprint(contact_api_bp)

    app.register_blueprint(domains_bp)

    app.register_blueprint(api_keys_bp)

    app.register_blueprint(statistics_bp)

    app.register_blueprint(statistics_api_bp)

    app.register_blueprint(settings_bp)

    # ---------------------------
    # Authentication
    # ---------------------------

    if app.config["PREVIEW_ONLY"]:

        from routes.auth_preview import auth_bp

    else:

        from routes.auth import auth_bp

    app.register_blueprint(auth_bp)

    # ---------------------------
    # Administrator blueprint
    # ---------------------------

    if not app.config["PREVIEW_ONLY"]:

        from routes.admin import admin_bp

        app.register_blueprint(admin_bp)

    if "auth.login" not in app.view_functions:

        raise RuntimeError(
            "Authentication login endpoint is missing"
        )


# ---------------------------
# Configure trusted proxy
# ---------------------------

def configure_proxy(app: Flask) -> None:

    if app.config["PREVIEW_ONLY"]:

        return

    x_for = int(
        app.config.get("PROXY_X_FOR", 0)
    )

    x_proto = int(
        app.config.get("PROXY_X_PROTO", 0)
    )

    if x_for or x_proto:

        app.wsgi_app = ProxyFix(

            app.wsgi_app,

            x_for=x_for,

            x_proto=x_proto,

            x_host=0,

            x_port=0,

            x_prefix=0,

        )


# ---------------------------
# Application routes
# ---------------------------

def register_routes(app: Flask) -> None:

    # ---------------------------
    # Home
    # ---------------------------

    @app.get("/")
    def index():

        return redirect(
            url_for("auth.login")
        )

    # ---------------------------
    # Health check
    # ---------------------------

    @app.get("/health")
    @limiter.exempt
    def health():

        return jsonify({

            "status": "ok",

        }), 200

    # ---------------------------
    # Readiness check
    # ---------------------------

    @app.get("/ready")
    @limiter.exempt
    def ready():

        if app.config["PREVIEW_ONLY"]:

            return jsonify({

                "status": "preview",

            }), 200

        try:

            db.session.execute(
                text("SELECT 1")
            )

            get_redis().ping()

            return jsonify({

                "status": "ready",

            }), 200

        except Exception as error:

            app.logger.warning(

                "Readiness check failed: %s",

                type(error).__name__,

            )

            return jsonify({

                "status": "unavailable",

            }), 503

        finally:

            db.session.remove()


# ---------------------------
# Request hooks
# ---------------------------

def register_request_hooks(app: Flask) -> None:

    # ---------------------------
    # Protect preview mode
    # ---------------------------

    @app.before_request
    def protect_preview():

        preview = app.config["PREVIEW_ONLY"]

        endpoint = request.endpoint or ""

        if preview:

            if (
                app.config["APP_ENV"] != "development"
                or not app.debug
            ):

                abort(403)

            if request.remote_addr not in (
                "127.0.0.1",
                "::1",
            ):

                abort(403)

        if endpoint == "dashboard.preview":

            if not preview:

                abort(404)

            if session.get("preview_verified") is not True:

                return redirect(
                    url_for("auth.login")
                )

        if endpoint == "dashboard.index" and preview:

            abort(503)

    # ---------------------------
    # Security headers
    # ---------------------------

    @app.after_request
    def security_headers(response):

        response.headers[
            "X-Content-Type-Options"
        ] = "nosniff"

        response.headers[
            "X-Frame-Options"
        ] = "DENY"

        response.headers.setdefault(

            "Referrer-Policy",

            "strict-origin-when-cross-origin",

        )

        response.headers.setdefault(

            "Content-Security-Policy",

            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "object-src 'none'; "
            "form-action 'self'",

        )

        response.headers[
            "Permissions-Policy"
        ] = (
            "camera=(), "
            "microphone=(), "
            "geolocation=()"
        )

        if (
            app.config["APP_ENV"] == "production"
            and request.is_secure
        ):

            response.headers[
                "Strict-Transport-Security"
            ] = "max-age=31536000"

        # ---------------------------
        # Protect private pages
        # ---------------------------

        endpoint = request.endpoint or ""

        if endpoint.startswith(
            (
                "auth.",
                "dashboard.",
                "domains.",
                "api_keys.",
                "emails.",
                "email_api.",
                "history.",
                "templates.",
                "template_api.",
                "contacts.",
                "contact_lists.",
                "contact_api.",
                "statistics.",
                "statistics_api.",
                "settings.",
                "admin.",
            )
        ) or request.path.startswith("/api/"):

            response.headers[
                "Cache-Control"
            ] = "no-store, private"

            response.headers[
                "Pragma"
            ] = "no-cache"

            response.headers[
                "Referrer-Policy"
            ] = "no-referrer"

            response.headers[
                "X-Robots-Tag"
            ] = "noindex, nofollow"

        return response


# ---------------------------
# Error handlers
# ---------------------------

def register_error_handlers(app: Flask) -> None:

    @app.errorhandler(HTTPException)
    def handle_http_error(error):

        response = error.get_response()

        if request.path.startswith("/api/"):

            response.set_data(

                app.json.dumps({

                    "success": False,

                    "error": error.name.lower().replace(
                        " ",
                        "_",
                    ),

                    "status": error.code,

                })

            )

            response.content_type = "application/json"

        return response


# ---------------------------
# Application factory
# ---------------------------

def create_app() -> Flask:

    app = Flask(__name__)

    app.config.from_object(Config)

    # ---------------------------
    # Administrator configuration
    # ---------------------------

    app.config["ADMIN_TOTP_KEY"] = os.environ.get(

        "ADMIN_TOTP_KEY",

        "",

    )

    # ---------------------------
    # Development configuration
    # ---------------------------

    if app.config["APP_ENV"] == "development":

        app.config["DEBUG"] = True

    validate_config(app.config)

    if (
        app.config["PREVIEW_ONLY"]
        and app.config["APP_ENV"] != "development"
    ):

        raise RuntimeError(
            "Preview mode is restricted to development"
        )

    # ---------------------------
    # Logging
    # ---------------------------

    log_level = str(
        app.config.get("LOG_LEVEL", "INFO")
    ).upper()

    app.logger.setLevel(

        getattr(
            logging,
            log_level,
            logging.INFO,
        )

    )

    # ---------------------------
    # Initialize application
    # ---------------------------

    configure_proxy(app)

    register_extensions(app)

    register_blueprints(app)

    register_routes(app)

    register_request_hooks(app)

    register_error_handlers(app)

    return app


# ---------------------------
# WSGI application
# ---------------------------

app = create_app()

celery = app.extensions.get("celery")


# ---------------------------
# Local development server
# ---------------------------

if __name__ == "__main__":

    if app.config["APP_ENV"] != "development":

        raise RuntimeError(
            "Use a production WSGI server"
        )

    app.run(

        host="127.0.0.1",

        port=5000,

        debug=True,

    )