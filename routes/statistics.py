from __future__ import annotations

import io
import json
import uuid

from pathlib import Path
from ipaddress import ip_address

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from flask_login import current_user

from sqlalchemy.exc import SQLAlchemyError

from extensions import db, limiter

from forms.statistics import StatisticsFilterForm

from services.statistics_service import (
    StatisticsService,
    StatisticsError,
)

from services.statistics_export_service import (
    StatisticsExportService,
)


# ---------------------------
# Statistics blueprint
# ---------------------------

statistics_bp = Blueprint(
    "statistics",
    __name__,
    url_prefix="/statistics",
)


# ---------------------------
# Preview mode
# ---------------------------

def is_preview() -> bool:

    return bool(
        current_app.config.get("PREVIEW_ONLY")
    )


# ---------------------------
# Route protection
# ---------------------------

@statistics_bp.before_request
def protect_statistics():

    if is_preview():

        try:

            local = ip_address(
                request.remote_addr or ""
            ).is_loopback

        except ValueError:

            local = False

        if (
            not current_app.debug
            or current_app.config.get("APP_ENV")
            != "development"
            or not local
        ):

            abort(403)

        if not session.get("preview_verified"):

            return redirect(
                url_for("auth.login")
            )

        if request.method not in ("GET", "HEAD"):

            abort(403)

        return None

    if not current_user.is_authenticated:

        return redirect(
            url_for("auth.login")
        )

    if (
        not current_user.is_active
        or not current_user.is_email_verified
    ):

        abort(403)

    return None


# ---------------------------
# Current user
# ---------------------------

def get_user_id() -> uuid.UUID:

    try:

        return uuid.UUID(
            str(current_user.get_id())
        )

    except (
        ValueError,
        TypeError,
        AttributeError,
    ):

        abort(401)


# ---------------------------
# Translations
# ---------------------------

def get_translations():

    locale = session.get(
        "lang",
        current_app.config.get(
            "DEFAULT_LANGUAGE",
            "fr",
        ),
    )

    if locale not in ("fr", "en"):

        locale = "fr"

    path = (
        Path(current_app.root_path)
        / "l10n"
        / f"{locale}.json"
    )

    with path.open(encoding="utf-8") as file:

        return locale, json.load(file)


# ---------------------------
# Resolve request period
# ---------------------------

def get_period():

    return StatisticsService.resolve_period(
        period=request.args.get(
            "period",
            "30days",
        ),
        start_date=request.args.get("start"),
        end_date=request.args.get("end"),
    )


# ---------------------------
# Statistics dashboard
# ---------------------------

@statistics_bp.get("")
@statistics_bp.get("/")
@limiter.limit("30 per minute")
def index():

    locale, translations = get_translations()

    statistics_text = translations["statistics"]

    preview = is_preview()

    form = StatisticsFilterForm(
        request.args
    )

    try:

        if not form.validate():

            raise StatisticsError(
                "invalid_period"
            )

        period = get_period()

    except StatisticsError as error:

        flash(
            statistics_text["errors"].get(
                str(error),
                statistics_text["errors"][
                    "invalid_period"
                ],
            ),
            "error",
        )

        return redirect(
            url_for(
                "statistics.index",
                period="30days",
            )
        )

    if preview:

        statistics = (
            StatisticsService.get_preview(period)
        )

    else:

        statistics = (
            StatisticsService.get_statistics(
                get_user_id(),
                period,
            )
        )

    account = (
        "A"
        if preview
        else (
            getattr(
                current_user,
                "full_name",
                "",
            )
            or getattr(
                current_user,
                "email",
                "",
            )
            or "A"
        )
    )

    return render_template(
        "statistics/index.html",
        dashboard_locale=locale,
        dashboard_text=translations["dashboard"],
        statistics_text=statistics_text,
        statistics=statistics,
        metrics=statistics["metrics"],
        period=statistics["period"],
        form=form,
        preview_mode=preview,
        is_preview=preview,
        active_menu="statistics",
        account_initial=(
            account.strip()[:1].upper()
            or "A"
        ),
        home_url=url_for(
            "dashboard.preview"
            if preview
            else "dashboard.index"
        ),
    )


# ---------------------------
# Export statistics
# ---------------------------

@statistics_bp.get("/export")
@limiter.limit("5 per minute")
def export():

    if is_preview():

        abort(403)

    try:

        period = get_period()

    except StatisticsError:

        abort(400)

    statistics = (
        StatisticsService.get_statistics(
            get_user_id(),
            period,
        )
    )

    content = (
        StatisticsExportService.export_csv(
            statistics
        )
    )

    filename = (
        "yeslek-statistics-"
        f"{period.start.date().isoformat()}.csv"
    )

    return send_file(
        io.BytesIO(content),
        mimetype="text/csv",
        as_attachment=True,
        download_name=filename,
        max_age=0,
    )


# ---------------------------
# Response security
# ---------------------------

@statistics_bp.after_request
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

@statistics_bp.errorhandler(SQLAlchemyError)
def database_error(error):

    db.session.rollback()

    current_app.logger.error(
        "Statistics database operation failed"
    )

    abort(503)