# ---------------------------
# Python base image
# ---------------------------

FROM python:3.12-slim


# ---------------------------
# Environment variables
# ---------------------------

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_ENV=production \
    PREVIEW_ONLY=false \
    PORT=8080


# ---------------------------
# Working directory
# ---------------------------

WORKDIR /app


# ---------------------------
# Python dependencies
# ---------------------------

COPY requirements.txt .

RUN python -m pip install --no-cache-dir -r requirements.txt \
    && python -m pip check


# ---------------------------
# Non-root application user
# ---------------------------

RUN groupadd --gid 10001 yeslek \
    && useradd --uid 10001 \
        --gid yeslek \
        --no-create-home \
        --no-log-init \
        --shell /usr/sbin/nologin \
        yeslek


# ---------------------------
# Copy application
# ---------------------------

COPY --chown=yeslek:yeslek . .


# ---------------------------
# Celery Beat storage
# ---------------------------

RUN mkdir -p /app/celerybeat \
    && chown yeslek:yeslek /app/celerybeat \
    && chmod 750 /app/celerybeat


# ---------------------------
# Application user
# ---------------------------

USER yeslek


# ---------------------------
# Expose application port
# ---------------------------

EXPOSE 8080


# ---------------------------
# Start Gunicorn
# ---------------------------

CMD ["gunicorn", "--config", "gunicorn.conf.py", "app:app"]