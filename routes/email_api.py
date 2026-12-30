from __future__ import annotations

import uuid

from flask import (
    Blueprint,
    jsonify,
    request,
    g,
)

from extensions import limiter, csrf

from middleware.api_key_auth import require_api_key

from repositories.email_repository import EmailRepository

from services.email_send_service import (
    EmailSendService,
    EmailSendError,
)


# ---------------------------
# Email API blueprint
# ---------------------------

email_api_bp = Blueprint(
    "email_api",
    __name__,
    url_prefix="/api/v1/emails",
)


# ---------------------------
# API response
# ---------------------------

def _error(code: str, status: int):

    return jsonify({

        "success": False,

        "error": code,

    }), status


# ---------------------------
# Send email API
# ---------------------------

@email_api_bp.post("/send")
@csrf.exempt
@limiter.limit("30 per minute")
@require_api_key("emails:send")
@limiter.limit(
    "60 per hour",
    key_func=lambda: str(g.api_user_id),
)
def send():

    if not request.is_json:

        return _error(
            "invalid_content_type",
            415,
        )

    payload = request.get_json(
        silent=True
    )

    if not isinstance(payload, dict):

        return _error(
            "invalid_payload",
            400,
        )

    idempotency_key = request.headers.get(
        "Idempotency-Key",
        "",
    )

    if "attachments" in payload:

        return _error(
            "api_attachments_not_supported",
            400,
        )

    values = {

        "sender_email": payload.get("from", ""),

        "sender_name": payload.get("from_name", ""),

        "recipients": payload.get("to", []),

        "cc": payload.get("cc", []),

        "bcc": payload.get("bcc", []),

        "reply_to": payload.get("reply_to", ""),

        "subject": payload.get("subject", ""),

        "text_body": payload.get("text", ""),

        "html_body": payload.get("html", ""),

    }

    try:

        message = EmailSendService.create_message(

            user_id=g.api_user_id,

            api_key_id=g.api_key_id,

            idempotency_key=idempotency_key,

            source="api",

            values=values,

        )

    except EmailSendError as exc:

        code = str(exc)

        statuses = {

            "permission_denied": 403,

            "sender_not_authorized": 403,

            "idempotency_conflict": 409,

            "quota_daily_exceeded": 429,

            "quota_monthly_exceeded": 429,

            "operation_failed": 503,

        }

        return _error(
            code,
            statuses.get(code, 400),
        )

    return jsonify({

        "success": True,

        "id": str(message.id),

        "status": message.status,

    }), 202


# ---------------------------
# Get email status
# ---------------------------

@email_api_bp.get("/<uuid:message_id>")
@limiter.limit("60 per minute")
@require_api_key("emails:read")
def status(message_id: uuid.UUID):

    message = EmailRepository.get_owned(
        message_id,
        g.api_user_id,
    )

    if message is None:

        return _error(
            "message_not_found",
            404,
        )

    return jsonify({

        "success": True,

        "id": str(message.id),

        "status": message.status,

        "created_at": message.created_at.isoformat(),

        "sent_at": (
            message.sent_at.isoformat()
            if message.sent_at
            else None
        ),

        "delivered_at": (
            message.delivered_at.isoformat()
            if message.delivered_at
            else None
        ),

    })


# ---------------------------
# API cache protection
# ---------------------------

@email_api_bp.after_request
def prevent_cache(response):

    response.headers["Cache-Control"] = "no-store"

    return response