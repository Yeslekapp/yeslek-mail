
from __future__ import annotations

import os

from datetime import timedelta
from typing import Any, Mapping

from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool, QueuePool


# ---------------------------
# Environment helpers
# ---------------------------

def _env_bool(
    name: str,
    default: bool = False,
) -> bool:

    value = os.getenv(name)

    if value is None:
        return default

    normalized = value.strip().lower()

    if normalized in ("true", "1", "yes", "on"):
        return True

    if normalized in ("false", "0", "no", "off"):
        return False

    raise RuntimeError(
        f"Invalid boolean value for {name}"
    )


def _env_int(
    name: str,
    default: int,
    minimum: int = 0,
) -> int:

    try:

        value = int(
            os.getenv(name, str(default))
        )

    except (ValueError, TypeError):

        raise RuntimeError(
            f"Invalid integer value for {name}"
        ) from None

    if value < minimum:

        raise RuntimeError(
            f"Invalid value for {name}"
        )

    return value


# ---------------------------
# PostgreSQL URL
# ---------------------------

def _database_url() -> str | None:

    url = os.getenv(
        "DATABASE_URL",
        "",
    ).strip()

    if url:

        if url.startswith("postgres://"):

            return url.replace(
                "postgres://",
                "postgresql+psycopg://",
                1,
            )

        if url.startswith("postgresql://"):

            return url.replace(
                "postgresql://",
                "postgresql+psycopg://",
                1,
            )

        return url

    # ---------------------------
    # Google Cloud SQL
    # ---------------------------

    instance = os.getenv(
        "INSTANCE_CONNECTION_NAME",
        "",
    ).strip()

    if not instance:

        return None

    database = os.getenv("DB_NAME")

    username = os.getenv("DB_USER")

    password = os.getenv("DB_PASSWORD")

    if not all(
        (database, username, password)
    ):

        raise RuntimeError(
            "Cloud SQL configuration is incomplete"
        )

    connection_url = URL.create(

        drivername="postgresql+psycopg",

        username=username,

        password=password,

        database=database,

        query={

            "host": f"/cloudsql/{instance}",

        },

    )

    return connection_url.render_as_string(
        hide_password=False
    )


# ---------------------------
# Application configuration
# ---------------------------

class Config:

    # ---------------------------
    # Application
    # ---------------------------

    APP_NAME = "Yeslek Mail"

    APP_ENV = os.getenv(
        "APP_ENV",
        "production",
    ).strip().lower()

    PREVIEW_ONLY = _env_bool(
        "PREVIEW_ONLY",
        False,
    )

    SECRET_KEY = os.getenv("SECRET_KEY")

    DEFAULT_LANGUAGE = "fr"

    SUPPORTED_LANGUAGES = (
        "fr",
        "en",
    )

    # ---------------------------
    # Google Cloud
    # ---------------------------

    GOOGLE_CLOUD_PROJECT = os.getenv(
        "GOOGLE_CLOUD_PROJECT"
    )

    INSTANCE_CONNECTION_NAME = os.getenv(
        "INSTANCE_CONNECTION_NAME"
    )

    CLOUD_RUN_SERVICE = os.getenv(
        "K_SERVICE"
    )

    # ---------------------------
    # Session security
    # ---------------------------

    SESSION_COOKIE_NAME = "yeslek_mail_session"

    SESSION_COOKIE_HTTPONLY = True

    SESSION_COOKIE_SECURE = (
        APP_ENV == "production"
        or _env_bool(
            "SESSION_COOKIE_SECURE",
            False,
        )
    )

    SESSION_COOKIE_SAMESITE = "Lax"

    SESSION_COOKIE_PATH = "/"

    PERMANENT_SESSION_LIFETIME = timedelta(
        days=1825,
    )

    SESSION_REFRESH_EACH_REQUEST = True

    # ---------------------------
    # CSRF protection
    # ---------------------------

    WTF_CSRF_ENABLED = True

    WTF_CSRF_SSL_STRICT = True

    WTF_CSRF_TIME_LIMIT = 3600

    # ---------------------------
    # PostgreSQL
    # ---------------------------

    SQLALCHEMY_DATABASE_URI = _database_url()

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SQLALCHEMY_ECHO = False

    DB_POOL_SIZE = _env_int(
        "DB_POOL_SIZE",
        3,
        minimum=1,
    )

    DB_MAX_OVERFLOW = _env_int(
        "DB_MAX_OVERFLOW",
        2,
        minimum=0,
    )

    DB_POOL_TIMEOUT = _env_int(
        "DB_POOL_TIMEOUT",
        15,
        minimum=1,
    )

    DB_POOL_RECYCLE = _env_int(
        "DB_POOL_RECYCLE",
        300,
        minimum=1,
    )

    SQLALCHEMY_ENGINE_OPTIONS = (

        {
            "poolclass": NullPool,

            "connect_args": {
                "connect_timeout": 5,
            },
        }

        if APP_ENV == "production"

        else {

            "poolclass": QueuePool,

            "pool_size": DB_POOL_SIZE,

            "max_overflow": DB_MAX_OVERFLOW,

            "pool_timeout": DB_POOL_TIMEOUT,

            "pool_recycle": DB_POOL_RECYCLE,

            "pool_pre_ping": True,

            "pool_use_lifo": True,

            "pool_reset_on_return": "rollback",

            "connect_args": {
                "connect_timeout": 10,
            },

        }

    )

    # ---------------------------
    # Redis
    # ---------------------------

    REDIS_URL = os.getenv("REDIS_URL")

    REDIS_SOCKET_TIMEOUT = 3

    REDIS_CONNECT_TIMEOUT = 3

    # ---------------------------
    # Rate limiting
    # ---------------------------

    RATELIMIT_ENABLED = True

    RATELIMIT_DEFAULT = "120 per minute"

    RATELIMIT_KEY_PREFIX = "yeslek-mail"

    RATELIMIT_HEADERS_ENABLED = True

    RATELIMIT_STORAGE_URI = (
        "memory://"
        if PREVIEW_ONLY
        else REDIS_URL
    )

    RATELIMIT_STRATEGY = "moving-window"

    RATELIMIT_SWALLOW_ERRORS = False

    RATELIMIT_IN_MEMORY_FALLBACK_ENABLED = False

    RATELIMIT_STORAGE_OPTIONS = (
        {}
        if PREVIEW_ONLY
        else {

            "socket_connect_timeout": 3,

            "socket_timeout": 3,

        }
    )

    # ---------------------------
    # Authentication access
    # ---------------------------

    AUTH_PUBLIC_SIGNUP_ENABLED = _env_bool(
        "AUTH_PUBLIC_SIGNUP_ENABLED",
        True,
    )

    # ---------------------------
    # OTP security
    # ---------------------------

    OTP_PEPPER = os.getenv("OTP_PEPPER")

    OTP_LENGTH = 4

    OTP_EXPIRATION_SECONDS = 300

    OTP_MAX_ATTEMPTS = 5

    OTP_RESEND_SECONDS = 60

    OTP_HMAC_ALGORITHM = "sha256"

    # ---------------------------
    # OTP abuse protection
    # ---------------------------

    OTP_LOCK_SECONDS = 900

    OTP_ATTEMPT_WINDOW_SECONDS = 900

    OTP_REQUEST_WINDOW_SECONDS = 900

    OTP_MAX_REQUESTS_PER_EMAIL = 3

    OTP_MAX_REQUESTS_PER_IP = 10

    # ---------------------------
    # Brevo - Authentication OTP
    # ---------------------------

    BREVO_API_KEY = os.getenv(
        "BREVO_API_KEY",
        "",
    ).strip()

    BREVO_FROM_EMAIL = os.getenv(
        "BREVO_FROM_EMAIL",
        "",
    ).strip()

    BREVO_FROM_NAME = os.getenv(
        "BREVO_FROM_NAME",
        "Yeslek Mail",
    ).strip()

    BREVO_TIMEOUT_SECONDS = _env_int(
        "BREVO_TIMEOUT_SECONDS",
        10,
        minimum=1,
    )

    # ---------------------------
    # SMTP / Postfix
    # ---------------------------

    SMTP_HOST = os.getenv("SMTP_HOST")

    SMTP_PORT = _env_int(
        "SMTP_PORT",
        587,
        minimum=1,
    )

    SMTP_USERNAME = os.getenv(
        "SMTP_USERNAME"
    )

    SMTP_PASSWORD = os.getenv(
        "SMTP_PASSWORD"
    )

    SMTP_FROM_EMAIL = os.getenv(
        "SMTP_FROM_EMAIL"
    )

    SMTP_FROM_NAME = os.getenv(
        "SMTP_FROM_NAME",
        "Yeslek Mail",
    )

    SMTP_USE_TLS = _env_bool(
        "SMTP_USE_TLS",
        True,
    )

    SMTP_USE_SSL = _env_bool(
        "SMTP_USE_SSL",
        False,
    )

    SMTP_TIMEOUT_SECONDS = _env_int(
        "SMTP_TIMEOUT_SECONDS",
        20,
        minimum=1,
    )

    # ---------------------------
    # Email configuration
    # ---------------------------

    EMAIL_RETENTION_DAYS = _env_int(
        "EMAIL_RETENTION_DAYS",
        30,
        minimum=1,
    )

    # ---------------------------
    # Celery
    # ---------------------------

    CELERY_BROKER_URL = (
        os.getenv("CELERY_BROKER_URL")
        or REDIS_URL
    )

    CELERY_RESULT_BACKEND = os.getenv(
        "CELERY_RESULT_BACKEND"
    )

    CELERY = {

        "broker_url": CELERY_BROKER_URL,

        "result_backend": CELERY_RESULT_BACKEND,

        "task_serializer": "json",

        "result_serializer": "json",

        "accept_content": [
            "json",
        ],

        "timezone": "UTC",

        "enable_utc": True,

        "task_ignore_result": True,

        "broker_connection_retry_on_startup": True,

        "task_default_queue": "yeslek-mail",

        "worker_prefetch_multiplier": 1,

        "broker_connection_timeout": 5,

    }

    # ---------------------------
    # Reverse proxy
    # ---------------------------

    PROXY_X_FOR = _env_int(
        "PROXY_X_FOR",
        0,
    )

    PROXY_X_PROTO = _env_int(
        "PROXY_X_PROTO",
        0,
    )

    # ---------------------------
    # Request protection
    # ---------------------------

    MAX_CONTENT_LENGTH = (
        12 * 1024 * 1024
    )

    MAX_FORM_MEMORY_SIZE = (
        1024 * 1024
    )

    MAX_FORM_PARTS = 100

    # ---------------------------
    # Pagination
    # ---------------------------

    DEFAULT_PAGE_SIZE = 25

    MAX_PAGE_SIZE = 100

    # ---------------------------
    # Dashboard
    # ---------------------------

    DASHBOARD_ACTIVITY_DAYS = 7

    DASHBOARD_RECENT_EMAILS_LIMIT = 10

    # ---------------------------
    # Logging
    # ---------------------------

    LOG_LEVEL = os.getenv(
        "LOG_LEVEL",
        "INFO",
    ).upper()

    # ---------------------------
    # Domain configuration
    # ---------------------------

    DOMAIN_SPF_INCLUDE = os.getenv(
        "DOMAIN_SPF_INCLUDE",
        "",
    ).strip() or None


# ---------------------------
# Configuration validation
# ---------------------------

def validate_config(
    config: Mapping[str, Any],
) -> None:

    app_env = config.get("APP_ENV")

    preview_only = config.get("PREVIEW_ONLY")

    secret_key = config.get("SECRET_KEY")

    otp_pepper = config.get("OTP_PEPPER")

    database_url = config.get(
        "SQLALCHEMY_DATABASE_URI"
    )

    redis_url = config.get("REDIS_URL")

    # ---------------------------
    # Environment validation
    # ---------------------------

    if app_env not in (
        "development",
        "production",
        "testing",
    ):

        raise RuntimeError(
            "Invalid APP_ENV"
        )

    if preview_only and app_env != "development":

        raise RuntimeError(
            "PREVIEW_ONLY is restricted to development"
        )

    if app_env == "production" and config.get("DEBUG"):

        raise RuntimeError(
            "Debug mode is forbidden in production"
        )

    if config.get("CLOUD_RUN_SERVICE") and preview_only:

        raise RuntimeError(
            "Preview mode is forbidden on Cloud Run"
        )

    # ---------------------------
    # Secret key validation
    # ---------------------------

    if (
        not isinstance(secret_key, str)
        or len(secret_key) < 32
    ):

        raise RuntimeError(
            "SECRET_KEY must contain at least 32 characters"
        )

    # ---------------------------
    # Session validation
    # ---------------------------

    if (
        app_env == "production"
        and not config.get("SESSION_COOKIE_SECURE")
    ):

        raise RuntimeError(
            "Secure session cookies are required in production"
        )

    # ---------------------------
    # SMTP validation
    # ---------------------------

    if (
        config.get("SMTP_USE_TLS")
        and config.get("SMTP_USE_SSL")
    ):

        raise RuntimeError(
            "SMTP TLS and SSL cannot be enabled together"
        )

    smtp_port = config.get("SMTP_PORT", 0)

    if not 1 <= smtp_port <= 65535:

        raise RuntimeError(
            "Invalid SMTP_PORT"
        )

    smtp_timeout = config.get(
        "SMTP_TIMEOUT_SECONDS",
        0,
    )

    if not 1 <= smtp_timeout <= 120:

        raise RuntimeError(
            "Invalid SMTP_TIMEOUT_SECONDS"
        )

    smtp_username = config.get(
        "SMTP_USERNAME"
    )

    smtp_password = config.get(
        "SMTP_PASSWORD"
    )

    if bool(smtp_username) != bool(smtp_password):

        raise RuntimeError(
            "SMTP_USERNAME and SMTP_PASSWORD must be configured together"
        )

    if (
        smtp_username
        and not config.get("SMTP_USE_TLS")
        and not config.get("SMTP_USE_SSL")
    ):

        raise RuntimeError(
            "SMTP authentication requires TLS or SSL"
        )

    # ---------------------------
    # Email retention validation
    # ---------------------------

    retention_days = config.get(
        "EMAIL_RETENTION_DAYS",
        30,
    )

    if not 1 <= retention_days <= 365:

        raise RuntimeError(
            "EMAIL_RETENTION_DAYS must be between 1 and 365"
        )

    # ---------------------------
    # Preview mode
    # ---------------------------

    if preview_only:

        return

    # ---------------------------
    # Authentication access validation
    # ---------------------------

    if type(
        config.get("AUTH_PUBLIC_SIGNUP_ENABLED")
    ) is not bool:

        raise RuntimeError(
            "Invalid AUTH_PUBLIC_SIGNUP_ENABLED"
        )

    # ---------------------------
    # Brevo OTP validation
    # ---------------------------

    if not config.get("BREVO_API_KEY"):

        raise RuntimeError(
            "BREVO_API_KEY is not configured"
        )

    if not config.get("BREVO_FROM_EMAIL"):

        raise RuntimeError(
            "BREVO_FROM_EMAIL is not configured"
        )

    if not config.get("BREVO_FROM_NAME"):

        raise RuntimeError(
            "BREVO_FROM_NAME is not configured"
        )

    if not 1 <= config.get(
        "BREVO_TIMEOUT_SECONDS", 0
    ) <= 60:

        raise RuntimeError(
            "Invalid BREVO_TIMEOUT_SECONDS"
        )

    # ---------------------------
    # Database validation
    # ---------------------------

    if not database_url:

        raise RuntimeError(
            "DATABASE_URL is not configured"
        )

    if not database_url.startswith(
        (
            "postgresql+psycopg://",
            "postgresql+psycopg2://",
        )
    ):

        raise RuntimeError(
            "A supported PostgreSQL URL is required"
        )

    # ---------------------------
    # Redis validation
    # ---------------------------

    if not redis_url:

        raise RuntimeError(
            "REDIS_URL is not configured"
        )

    if not redis_url.startswith(
        (
            "redis://",
            "rediss://",
        )
    ):

        raise RuntimeError(
            "Invalid REDIS_URL"
        )

    # ---------------------------
    # OTP pepper validation
    # ---------------------------

    if (
        not isinstance(otp_pepper, str)
        or len(otp_pepper) < 32
    ):

        raise RuntimeError(
            "OTP_PEPPER must contain at least 32 characters"
        )

    if otp_pepper == secret_key:

        raise RuntimeError(
            "OTP_PEPPER must differ from SECRET_KEY"
        )

    # ---------------------------
    # Celery validation
    # ---------------------------

    celery_config = config.get("CELERY")

    if not isinstance(celery_config, Mapping):

        raise RuntimeError(
            "Celery configuration is missing"
        )

    broker_url = celery_config.get(
        "broker_url"
    )

    if not broker_url:

        raise RuntimeError(
            "CELERY_BROKER_URL is not configured"
        )

    if not broker_url.startswith(
        (
            "redis://",
            "rediss://",
        )
    ):

        raise RuntimeError(
            "A supported Redis broker URL is required"
        )
