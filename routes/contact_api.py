from __future__ import annotations

from flask import (
    Blueprint,
    jsonify,
    request,
    g,
)

from sqlalchemy.exc import SQLAlchemyError

from extensions import db, limiter

from middleware.api_key_auth import require_api_key

from repositories.contact_repository import ContactRepository

from services.contact_service import ContactService


# ---------------------------
# Contacts API
# ---------------------------

contact_api_bp = Blueprint(
    "contact_api",
    __name__,
    url_prefix="/api/v1/contacts",
)


def error_response(code, status):

    return jsonify({
        "success": False,
        "error": code,
    }), status


def serialize(contact):

    return {
        "id": str(contact.id),
        "email": contact.email,
        "first_name": contact.first_name,
        "last_name": contact.last_name,
        "phone": contact.phone,
        "consent_status": contact.consent_status,
        "created_at": contact.created_at.isoformat(),
    }


# ---------------------------
# List contacts
# ---------------------------

@contact_api_bp.get("")
@contact_api_bp.get("/")
@limiter.limit("60 per minute")
@require_api_key("emails:read")
def index():

    page = request.args.get("page", 1, type=int)

    per_page = request.args.get(
        "per_page",
        25,
        type=int,
    )

    search = request.args.get("search", "").strip()

    status = request.args.get("status", "")

    if (
        not 1 <= page <= 1000
        or not 1 <= per_page <= 100
        or len(search) > 120
        or status not in ContactService.STATUSES | {""}
    ):

        return error_response("invalid_filters", 400)

    contacts, total = ContactRepository.list_by_user(
        g.api_user_id,
        search=search,
        status=status,
        page=page,
        per_page=per_page,
    )

    return jsonify({
        "success": True,
        "data": [
            serialize(contact)
            for contact in contacts
        ],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
        },
    })


# ---------------------------
# Contact detail
# ---------------------------

@contact_api_bp.get("/<uuid:contact_id>")
@limiter.limit("60 per minute")
@require_api_key("emails:read")
def detail(contact_id):

    contact = ContactRepository.get_by_id(
        g.api_user_id,
        contact_id,
    )

    if contact is None:

        return error_response("not_found", 404)

    return jsonify({
        "success": True,
        "data": serialize(contact),
    })


# ---------------------------
# API security
# ---------------------------

@contact_api_bp.after_request
def protect_response(response):

    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


@contact_api_bp.errorhandler(SQLAlchemyError)
def database_error(error):

    db.session.rollback()

    return error_response("operation_failed", 503)