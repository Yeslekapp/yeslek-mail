from __future__ import annotations
import os
import json

import uuid
from pathlib import Path
from typing import Any

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from flask_login import (
    current_user,
    login_required,
    logout_user,
)

from flask_wtf.csrf import validate_csrf

from wtforms.validators import ValidationError

from sqlalchemy.exc import SQLAlchemyError

from extensions import db, limiter

from services.dashboard_service import (
    DashboardService,
    DashboardSnapshot,
)


from services.session_service import (
    SessionService,
)

from services.settings_service import (
    SettingsError,
)


from services.dashboard_offer_service import (
    DashboardOfferService,
)
# ---------------------------
# Blueprint
# ---------------------------

dashboard_bp = Blueprint(

    "dashboard",

    __name__,

    url_prefix="/dashboard",

)


# ---------------------------
# Current locale
# ---------------------------

def _get_locale() -> str:

    locale = session.get("lang", "fr")

    return locale if locale in ("fr", "en") else "fr"


# ---------------------------
# Translations
# ---------------------------

def _get_translations(
    locale: str,
) -> dict[str, Any]:

    path = (

        Path(current_app.root_path)

        / "l10n"

        / f"{locale}.json"

    )

    with path.open(
        "r",
        encoding="utf-8",
    ) as file:

        translations = json.load(file)

    return translations["dashboard"]


# ---------------------------
# Number formatting
# ---------------------------

def _format_number(
    value: int | None,
    locale: str,
) -> str:

    if value is None:

        return "—"

    result = f"{value:,}"

    if locale == "fr":

        result = result.replace(
            ",",
            "\u202f",
        )

    return result


# ---------------------------
# Rate formatting
# ---------------------------

def _format_rate(
    value: float | None,
    locale: str,
) -> str:

    if value is None:

        return "—"

    result = f"{value:.2f}"

    if locale == "fr":

        result = result.replace(
            ".",
            ",",
        )

    return f"{result} %"


# ---------------------------
# Account initial
# ---------------------------

def _get_account_initial(
    translations: dict[str, Any],
    is_preview: bool = False,
) -> str:

    if is_preview:

        return "A"

    if current_user.is_authenticated:

        full_name = (
            getattr(
                current_user,
                "full_name",
                "",
            ) or ""
        ).strip()

        email = (
            getattr(
                current_user,
                "email",
                "",
            ) or ""
        ).strip()

        account_name = full_name or email

        if account_name:

            return account_name[0].upper()

    return translations["account"][0].upper()


# ---------------------------
# Render dashboard
# ---------------------------

def _render_dashboard(
    snapshot: DashboardSnapshot,
    locale: str,
    translations: dict[str, Any],
    is_preview: bool = False,
):

    stats = snapshot.stats

    metrics = [

        {

            "label": translations["stats"]["sent"],

            "value": _format_number(

                stats.sent if stats else None,

                locale,

            ),

            "color": "blue",

            "icon": "send",

        },

        {

            "label": translations["stats"]["delivered"],

            "value": _format_number(

                stats.delivered if stats else None,

                locale,

            ),

            "color": "green",

            "icon": "check",

        },

        {

            "label": translations["stats"]["failed"],

            "value": _format_number(

                stats.failed if stats else None,

                locale,

            ),

            "color": "red",

            "icon": "error",

        },

        {

            "label": translations["stats"]["delivery_rate"],

            "value": _format_rate(

                stats.delivery_rate if stats else None,

                locale,

            ),

            "color": "purple",

            "icon": "chart",

        },

    ]

    activity_max = max(

        1,

        max(

            (
                item.sent
                for item in snapshot.activity[-7:]
            ),

            default=0,

        ),

    )

    home_url = url_for(

        "dashboard.preview"

        if is_preview

        else "dashboard.index"

    )

    # ---------------------------
    # Commercial offers
    # ---------------------------

    configured_phone = (

        current_app.config.get(
            "YESLEK_MAIL_WHATSAPP_NUMBER"
        )

        or os.getenv(
            "YESLEK_MAIL_WHATSAPP_NUMBER"
        )

    )

    whatsapp_phone = (

        configured_phone

        if (
            isinstance(configured_phone, str)
            and not is_preview
        )

        else None

    )

    offer_text = translations["offers"]

    offers = DashboardOfferService.get_offers(

        phone=whatsapp_phone,

        messages=offer_text["messages"],

    )

    enterprise_url = (
        DashboardOfferService.contact_url(

            whatsapp_phone,

            offer_text["messages"][
                "enterprise"
            ],

        )
    )

    return render_template(

        "dashboard/index.html",

        dashboard_locale=locale,

        dashboard_text=translations,

        snapshot=snapshot,

        metrics=metrics,

        activity_max=activity_max,

        offers=offers,

        enterprise_url=enterprise_url,

        format_number=lambda value: (
            _format_number(
                value,
                locale,
            )
        ),

        is_preview=is_preview,

        preview_mode=is_preview,

        active_menu="dashboard",

        home_url=home_url,

        account_initial=_get_account_initial(

            translations=translations,

            is_preview=is_preview,

        ),

    )


# ---------------------------
# Private dashboard
# ---------------------------

@dashboard_bp.get("")
@dashboard_bp.get("/")
@login_required
@limiter.limit("30 per minute")
def index():

    if current_app.config.get(
        "PREVIEW_ONLY",
        False,
    ):

        abort(404)

    if not current_user.is_active:

        abort(403)

    if not current_user.is_email_verified:

        abort(403)

    user_id = current_user.get_id()

    if not user_id:

        abort(403)

    locale = _get_locale()

    translations = _get_translations(
        locale
    )

    # ---------------------------
    # Load real dashboard data
    # ---------------------------

    try:

        snapshot = DashboardService.get_snapshot(

            user_id=user_id,

            weekdays=translations["weekdays"],

            unavailable_recipient=translations[
                "recipient_unavailable"
            ],

        )

    except SQLAlchemyError:

        db.session.rollback()

        current_app.logger.error(
            "Dashboard database operation failed"
        )

        abort(503)

    except ValueError:

        current_app.logger.error(
            "Invalid dashboard parameters"
        )

        abort(500)

    return _render_dashboard(

        snapshot=snapshot,

        locale=locale,

        translations=translations,

    )


# ---------------------------
# Local preview
# ---------------------------

@dashboard_bp.get("/preview")
def preview():

    if not current_app.config.get(
        "PREVIEW_ONLY",
        False,
    ):

        abort(404)

    if current_app.config.get(
        "APP_ENV"
    ) != "development":

        abort(404)

    if not current_app.debug:

        abort(404)

    if request.remote_addr not in (

        "127.0.0.1",

        "::1",

    ):

        abort(404)

    if session.get(
        "preview_verified"
    ) is not True:

        return redirect(

            url_for("auth.login")

        )

    locale = _get_locale()

    translations = _get_translations(
        locale
    )

    snapshot = DashboardService.get_preview(

        translations["weekdays"],

    )

    return _render_dashboard(

        snapshot=snapshot,

        locale=locale,

        translations=translations,

        is_preview=True,

    )


# ---------------------------
# Logout
# ---------------------------

@dashboard_bp.post("/logout")
def logout():

    try:

        validate_csrf(

            request.form.get(
                "csrf_token"
            )

        )

    except ValidationError:

        abort(400)

    # ---------------------------
    # Preview logout
    # ---------------------------

    if current_app.config.get(
        "PREVIEW_ONLY",
        False,
    ):

        session.clear()

        return redirect(

            url_for("auth.login"),

            code=303,

        )

    # ---------------------------
    # Real logout
    # ---------------------------

    if current_user.is_authenticated:

        try:

            SessionService.revoke_current(

                uuid.UUID(
                    current_user.get_id()
                )

            )

        except SettingsError:

            current_app.logger.warning(
                "Session revocation failed during logout"
            )

            abort(503)

    logout_user()

    # Preserve Flask-Login's remember-cookie
    # removal instruction when clearing session.

    clear_remember_cookie = (
        session.get("_remember") == "clear"
    )

    session.clear()

    if clear_remember_cookie:

        session["_remember"] = "clear"

    return redirect(

        url_for("auth.login"),

        code=303,

    )


# ---------------------------
# Cache protection
# ---------------------------

@dashboard_bp.after_request
def prevent_cache(
    response: Response,
) -> Response:

    response.headers[
        "Cache-Control"
    ] = "no-store"

    response.headers[
        "Pragma"
    ] = "no-cache"

    return response