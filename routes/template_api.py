from __future__ import annotations

import uuid

from flask import (
    Blueprint,
    jsonify,
    request,
    g,
    current_app,
)

from sqlalchemy.exc import SQLAlchemyError

from extensions import db, limiter

from middleware.api_key_auth import (
    require_api_key,
)

from services.template_service import (
    TemplateService,
    TemplateError,
)


# ---------------------------
# Template API blueprint
# ---------------------------

template_api_bp = Blueprint(
    "template_api",
    __name__,
    url_prefix="/api/v1/templates",
)


# ---------------------------
# JSON error response
# ---------------------------

def _error(
    code: str,
    status: int,
):

    return jsonify({
        "success": False,
        "error": code,
    }), status


# ---------------------------
# Serialize template
# ---------------------------

def _serialize(
    template,
    include_body: bool = False,
) -> dict:

    result = {

        "id": str(template.id),

        "name": template.name,

        "description": template.description,

        "subject": template.subject,

        "format": template.body_format,

        "variables": template.variables,

        "active": template.is_active,

        "created_at": (
            template.created_at.isoformat()
        ),

        "updated_at": (
            template.updated_at.isoformat()
        ),

    }

    if include_body:

        result["body"] = template.body

    return result


# ---------------------------
# List active templates
# ---------------------------

@template_api_bp.get("")
@template_api_bp.get("/")
@limiter.limit("60 per minute")
@require_api_key("emails:read")
def index():

    page = request.args.get(
        "page",
        1,
        type=int,
    )

    per_page = request.args.get(
        "per_page",
        25,
        type=int,
    )

    search = request.args.get(
        "search",
        "",
    ).strip()

    if (
        not 1 <= page <= 1000
        or not 1 <= per_page <= 100
        or len(search) > 120
    ):

        return _error(
            "invalid_filters",
            400,
        )

    try:

        templates, total = (
            TemplateService.list_templates(
                user_id=g.api_user_id,
                search=search,
                page=page,
                per_page=per_page,
                active_only=True,
            )
        )

    except TemplateError as error:

        return _error(
            str(error),
            400,
        )

    return jsonify({

        "success": True,

        "data": [
            _serialize(template)
            for template in templates
        ],

        "pagination": {

            "page": page,

            "per_page": per_page,

            "total": total,

        },

    })


# ---------------------------
# Get active template
# ---------------------------

@template_api_bp.get(
    "/<uuid:template_id>"
)
@limiter.limit("60 per minute")
@require_api_key("emails:read")
def detail(
    template_id: uuid.UUID,
):

    try:

        template = (
            TemplateService.get_template(
                g.api_user_id,
                template_id,
            )
        )

    except TemplateError:

        return _error(
            "template_not_found",
            404,
        )

    if not template.is_active:

        return _error(
            "template_not_found",
            404,
        )

    return jsonify({

        "success": True,

        "data": _serialize(
            template,
            include_body=True,
        ),

    })


# ---------------------------
# Database errors
# ---------------------------

@template_api_bp.errorhandler(
    SQLAlchemyError
)
def handle_database_error(error):

    db.session.rollback()

    current_app.logger.error(
        "Template API database operation failed"
    )

    return _error(
        "operation_failed",
        503,
    )


# ---------------------------
# API response security
# ---------------------------

@template_api_bp.after_request
def protect_response(response):

    response.headers[
        "Cache-Control"
    ] = "no-store"

    response.headers[
        "Referrer-Policy"
    ] = "no-referrer"

    response.headers[
        "X-Content-Type-Options"
    ] = "nosniff"

    return response