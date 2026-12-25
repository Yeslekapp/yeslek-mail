from __future__ import annotations

import os


# ---------------------------
# Environment helpers
# ---------------------------

def env_int(
    name: str,
    default: int,
    minimum: int = 1,
) -> int:

    value = int(
        os.getenv(name, str(default))
    )

    if value < minimum:

        raise RuntimeError(
            f"Invalid configuration: {name}"
        )

    return value


# ---------------------------
# Server socket
# ---------------------------

bind = f"0.0.0.0:{env_int('PORT', 8080)}"


# ---------------------------
# Worker processes
# ---------------------------

workers = env_int(
    "WEB_CONCURRENCY",
    2,
)

worker_class = "gthread"

threads = env_int(
    "GUNICORN_THREADS",
    4,
)


# ---------------------------
# Request timeout
# ---------------------------

timeout = env_int(
    "GUNICORN_TIMEOUT",
    90,
)

graceful_timeout = 8

keepalive = 5


# ---------------------------
# Worker recycling
# ---------------------------

max_requests = 2000

max_requests_jitter = 200


# ---------------------------
# Application loading
# ---------------------------

preload_app = False

daemon = False

worker_tmp_dir = "/dev/shm"


# ---------------------------
# HTTP request limits
# ---------------------------

limit_request_line = 4094

limit_request_fields = 100

limit_request_field_size = 8190


# ---------------------------
# Proxy configuration
# ---------------------------

forwarded_allow_ips = ""

secure_scheme_headers = {}


# ---------------------------
# Logging
# ---------------------------

accesslog = "-"

errorlog = "-"

loglevel = os.getenv(
    "GUNICORN_LOG_LEVEL",
    "info",
).lower()

capture_output = True

access_log_format = (
    '%(h)s %(m)s %(U)s '
    '%(s)s %(b)s %(D)s'
)


# ---------------------------
# Process name
# ---------------------------

proc_name = "yeslek-mail"