from __future__ import annotations

import uuid
import ssl
from typing import Any

from flask import Flask, current_app

from flask_sqlalchemy import SQLAlchemy

from flask_migrate import Migrate

from flask_wtf.csrf import CSRFProtect

from flask_login import LoginManager

from flask_limiter import Limiter

from flask_limiter.util import get_remote_address

from redis import Redis

from celery import Celery, Task

from sqlalchemy.exc import SQLAlchemyError

from werkzeug.exceptions import ServiceUnavailable


# ---------------------------
# Database
# ---------------------------

db = SQLAlchemy(

    session_options={

        "expire_on_commit": False,

    },

)

# ---------------------------
# Database migrations
# ---------------------------

migrate = Migrate(

    compare_type=True,

    render_as_batch=False,

)


# ---------------------------
# CSRF protection
# ---------------------------

csrf = CSRFProtect()


# ---------------------------
# Login manager
# ---------------------------

login_manager = LoginManager()

login_manager.login_view = "auth.login"

login_manager.login_message = None

login_manager.session_protection = "strong"


# ---------------------------
# Load authenticated user
# ---------------------------

@login_manager.user_loader
def load_user(user_id: str):

    # ---------------------------
    # Disable real authentication
    # in preview mode
    # ---------------------------

    if current_app.config.get(
        "PREVIEW_ONLY",
        False,
    ):

        return None

    # ---------------------------
    # Validate user identifier
    # ---------------------------

    try:

        identifier = uuid.UUID(
            str(user_id)
        )

    except (
        ValueError,
        TypeError,
        AttributeError,
    ):

        return None

    # ---------------------------
    # Local imports
    # ---------------------------

    from models.user import User

    from services.session_service import (
        SessionService,
    )

    # ---------------------------
    # Retrieve user
    # ---------------------------

    try:

        user = db.session.get(

            User,

            identifier,

        )

        if user is None:

            return None

        if not user.is_active:

            return None

        if not user.is_email_verified:

            return None

        # ---------------------------
        # Validate PostgreSQL session
        # ---------------------------

        if not SessionService.validate(
            identifier
        ):

            return None

        return user

    except SQLAlchemyError:

        db.session.rollback()

        current_app.logger.warning(
            "Authentication database unavailable"
        )

        raise ServiceUnavailable() from None


# ---------------------------
# Rate limiter
# ---------------------------

limiter = Limiter(

    key_func=get_remote_address,

)


# ---------------------------
# Initialize Redis
# ---------------------------

def init_redis(app: Flask) -> Redis:

    existing = app.extensions.get(
        "redis"
    )

    if existing is not None:

        return existing

    redis_url = app.config.get(
        "REDIS_URL"
    )

    if not redis_url:

        raise RuntimeError(
            "REDIS_URL is not configured"
        )

    redis_options: dict[str, Any] = {

        "decode_responses": True,

        "socket_timeout": app.config.get(
            "REDIS_SOCKET_TIMEOUT",
            3,
        ),

        "socket_connect_timeout": app.config.get(
            "REDIS_CONNECT_TIMEOUT",
            3,
        ),

        "health_check_interval": 30,

    }

    # ---------------------------
    # Secure Redis connection
    # ---------------------------

    if redis_url.startswith("rediss://"):

        redis_options.update({

            "ssl_cert_reqs": ssl.CERT_REQUIRED,

            "ssl_check_hostname": True,

        })

    redis_client = Redis.from_url(

        redis_url,

        **redis_options,

    )

    app.extensions["redis"] = redis_client

    return redis_client


# ---------------------------
# Get Redis client
# ---------------------------

def get_redis() -> Redis:

    redis_client = current_app.extensions.get(
        "redis"
    )

    if redis_client is None:

        raise RuntimeError(
            "Redis has not been initialized"
        )

    return redis_client


# ---------------------------
# Register Celery workers
# ---------------------------

def register_celery_workers(
    celery_app: Celery,
) -> None:

    from workers.email_worker import (
        register_email_tasks,
    )

    from workers.privacy_worker import (
        register_privacy_tasks,
    )

    # ---------------------------
    # Email tasks
    # ---------------------------

    register_email_tasks(
        celery_app
    )

    # ---------------------------
    # Privacy tasks
    # ---------------------------

    register_privacy_tasks(
        celery_app
    )


# ---------------------------
# Configure Celery schedule
# ---------------------------

def configure_celery_schedule(
    celery_app: Celery,
) -> None:

    beat_schedule = dict(

        celery_app.conf.beat_schedule

        or {}

    )

    beat_schedule.update({

        # ---------------------------
        # Recover queued emails
        # ---------------------------

        "recover-queued-emails": {

            "task": "yeslek_mail.recover_emails",

            "schedule": 60.0,

            "options": {

                "queue": "yeslek-mail",

            },

        },

        # ---------------------------
        # Cleanup expired emails
        # ---------------------------

        "cleanup-expired-emails": {

            "task": "yeslek_mail.cleanup_emails",

            "schedule": 3600.0,

            "options": {

                "queue": "yeslek-mail",

            },

        },

        # ---------------------------
        # Cleanup privacy data
        # ---------------------------

        "cleanup-privacy": {

            "task": "yeslek_mail.cleanup_privacy",

            "schedule": 3600.0,

            "options": {

                "queue": "yeslek-mail",

            },

        },

    })

    celery_app.conf.beat_schedule = (
        beat_schedule
    )


# ---------------------------
# Initialize Celery
# ---------------------------

def init_celery(app: Flask) -> Celery:

    existing = app.extensions.get(
        "celery"
    )

    if existing is not None:

        return existing

    celery_config = app.config.get(
        "CELERY"
    )

    if not isinstance(
        celery_config,
        dict,
    ):

        raise RuntimeError(
            "CELERY configuration is missing"
        )

    if not celery_config.get(
        "broker_url"
    ):

        raise RuntimeError(
            "Celery broker URL is missing"
        )

    # ---------------------------
    # Flask application context
    # ---------------------------

    class FlaskTask(Task):

        def __call__(
            self,
            *args: Any,
            **kwargs: Any,
        ) -> Any:

            with app.app_context():

                return self.run(

                    *args,

                    **kwargs,

                )

    # ---------------------------
    # Create Celery application
    # ---------------------------

    celery_app = Celery(

        app.name,

        task_cls=FlaskTask,

    )

    celery_app.config_from_object(
        celery_config
    )

    # ---------------------------
    # Register workers
    # ---------------------------

    register_celery_workers(
        celery_app
    )

    configure_celery_schedule(
        celery_app
    )

    celery_app.set_default()

    app.extensions["celery"] = (
        celery_app
    )

    return celery_app


# ---------------------------
# Get Celery application
# ---------------------------

def get_celery() -> Celery:

    celery_app = current_app.extensions.get(
        "celery"
    )

    if celery_app is None:

        raise RuntimeError(
            "Celery has not been initialized"
        )

    return celery_app