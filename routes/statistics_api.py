from __future__ import annotations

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

from services.statistics_service import (
    StatisticsService,
    StatisticsError,
)


# ---------------------------
# Statistics API blueprint
# ---------------------------

statistics_api_bp = Blueprint(
    "statistics_api",
    __name__,
    url_prefix="/api/v1/statistics",
)


# ---------------------------
# Error response
# ---------------------------

def error_response(
    code: str,
    status: int,
):

    return jsonify({
        "success": False,
        "error": code,
    }), status


# ---------------------------
# Statistics response
# ---------------------------

def get_statistics_response(
    section: str | None = None,
):

    try:

        period = (
            StatisticsService.resolve_period(
                period=request.args.get(
                    "period",
                    "30days",
                ),
                start_date=request.args.get(
                    "start"
                ),
                end_date=request.args.get(
                    "end"
                ),
            )
        )

        statistics = (
            StatisticsService.get_statistics(
                g.api_user_id,
                period,
            )
        )

    except StatisticsError as error:

        return error_response(
            str(error),
            400,
        )

    data = (
        statistics
        if section is None
        else statistics[section]
    )

    return jsonify({
        "success": True,
        "period": statistics["period"],
        "data": data,
    })


# ---------------------------
# Overview
# ---------------------------

@statistics_api_bp.get("")
@statistics_api_bp.get("/")
@limiter.limit("30 per minute")
@require_api_key("emails:read")
def index():

    return get_statistics_response()


# ---------------------------
# Activity
# ---------------------------

@statistics_api_bp.get("/activity")
@limiter.limit("30 per minute")
@require_api_key("emails:read")
def activity():

    return get_statistics_response(
        "activity"
    )


# ---------------------------
# Domains
# ---------------------------

@statistics_api_bp.get("/domains")
@limiter.limit("30 per minute")
@require_api_key("emails:read")
def domains():

    return get_statistics_response(
        "domains"
    )


# ---------------------------
# Sources
# ---------------------------

@statistics_api_bp.get("/sources")
@limiter.limit("30 per minute")
@require_api_key("emails:read")
def sources():

    return get_statistics_response(
        "sources"
    )


# ---------------------------
# API security
# ---------------------------

@statistics_api_bp.after_request
def protect_response(response):

    response.headers["Cache-Control"] = (
        "no-store, private"
    )

    response.headers["Referrer-Policy"] = (
        "no-referrer"
    )

    response.headers["X-Content-Type-Options"] = (
        "nosniff"
    )

    return response


# ---------------------------
# Database errors
# ---------------------------

@statistics_api_bp.errorhandler(SQLAlchemyError)
def database_error(error):

    db.session.rollback()

    current_app.logger.error(
        "Statistics API database operation failed"
    )

    return error_response(
        "operation_failed",
        503,
    )