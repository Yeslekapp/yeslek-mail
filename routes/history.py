from __future__ import annotations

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
    session,
    url_for,
)

from flask_login import (
    current_user,
)

from sqlalchemy.exc import (
    SQLAlchemyError,
)

from extensions import (
    db,
    limiter,
)

from forms.history import (
    HistoryFilterForm,
)

from services.history_service import (
    HistoryError,
    HistoryFilters,
    HistoryService,
)


# ---------------------------
# History blueprint
# ---------------------------

history_bp = Blueprint(
    "history",
    __name__,
    url_prefix="/history",
)


# ---------------------------
# Preview mode
# ---------------------------

def _is_preview() -> bool:

    return bool(
        current_app.config.get(
            "PREVIEW_ONLY",
            False,
        )
    )


# ---------------------------
# Protect history routes
# ---------------------------

@history_bp.before_request
def protect_history():

    if _is_preview():

        if not current_app.debug:

            abort(404)

        if (
            current_app.config.get("APP_ENV")
            != "development"
        ):

            abort(404)

        try:

            is_local = ip_address(
                request.remote_addr or ""
            ).is_loopback

        except ValueError:

            is_local = False

        if not is_local:

            abort(403)

        if not session.get(
            "preview_verified"
        ):

            return redirect(
                url_for("auth.login")
            )

        if request.method not in (
            "GET",
            "HEAD",
        ):

            abort(403)

        return None

    # ---------------------------
    # Real authentication
    # ---------------------------

    if not current_user.is_authenticated:

        return redirect(
            url_for("auth.login")
        )

    if not current_user.is_active:

        abort(403)

    if not current_user.is_email_verified:

        abort(403)

    return None


# ---------------------------
# Get authenticated user ID
# ---------------------------

def _get_user_id() -> uuid.UUID:

    if not current_user.is_authenticated:

        abort(401)

    try:

        return uuid.UUID(
            str(
                current_user.get_id()
            )
        )

    except (
        ValueError,
        TypeError,
        AttributeError,
    ):

        abort(401)


# ---------------------------
# Load translations
# ---------------------------

def _get_translations():

    locale = session.get(
        "lang",
        current_app.config.get(
            "DEFAULT_LANGUAGE",
            "fr",
        ),
    )

    if locale not in (
        "fr",
        "en",
    ):

        locale = "fr"

    path = (
        Path(current_app.root_path)
        / "l10n"
        / f"{locale}.json"
    )

    with path.open(
        "r",
        encoding="utf-8",
    ) as file:

        translations = json.load(
            file
        )

    return locale, translations


# ---------------------------
# Account initial
# ---------------------------

def _get_account_initial() -> str:

    if _is_preview():

        return "A"

    name = (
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

    return (
        name.strip()[:1].upper()
        or "A"
    )


# ---------------------------
# Render history page
# ---------------------------

def _render(
    template: str,
    **context,
):

    locale, translations = (
        _get_translations()
    )

    preview = _is_preview()

    return render_template(

        template,

        locale=locale,

        dashboard_locale=locale,

        dashboard_text=(
            translations["dashboard"]
        ),

        history_text=(
            translations["history"]
        ),

        email_text=(
            translations["emails"]
        ),

        preview_mode=preview,

        is_preview=preview,

        active_menu="history",

        home_url=url_for(
            "dashboard.preview"
            if preview
            else "dashboard.index"
        ),

        account_initial=(
            _get_account_initial()
        ),

        **context,

    )


# ---------------------------
# Flash translated error
# ---------------------------

def _flash_error(
    error_code: str,
) -> None:

    _, translations = (
        _get_translations()
    )

    errors = translations[
        "history"
    ]["errors"]

    flash(
        errors.get(
            error_code,
            errors["operation_failed"],
        ),
        "error",
    )


# ---------------------------
# Email history
# ---------------------------

@history_bp.get("")
@history_bp.get("/")
@limiter.limit("60 per minute")
def index():

    form = HistoryFilterForm(
        request.args
    )

    if not form.validate():

        _flash_error(
            "invalid_filters"
        )

        return redirect(
            url_for("history.index")
        )

    try:

        page_number = int(
            request.args.get(
                "page",
                "1",
            )
        )

    except (
        ValueError,
        TypeError,
    ):

        _flash_error(
            "invalid_page"
        )

        return redirect(
            url_for("history.index")
        )

    filters = HistoryFilters(

        search=(
            form.search.data or ""
        ).strip(),

        status=(
            form.status.data or ""
        ),

        source=(
            form.source.data or ""
        ),

        date_from=form.date_from.data,

        date_to=form.date_to.data,

        page=page_number,

        per_page=form.per_page.data,

    )

    locale, _ = _get_translations()

    try:

        if _is_preview():

            history_page = (
                HistoryService.get_preview_history(
                    filters,
                    locale,
                )
            )

            statistics = (
                HistoryService.get_preview_statistics()
            )

        else:

            user_id = _get_user_id()

            history_page = (
                HistoryService.get_history(
                    user_id,
                    filters,
                )
            )

            statistics = (
                HistoryService.get_statistics(
                    user_id
                )
            )

        # ---------------------------
        # Handle out-of-range pages
        # ---------------------------

        if (
            history_page.page
            > history_page.pages
        ):

            return redirect(
                url_for(
                    "history.index",
                    page=history_page.pages,
                    **filters.to_query(),
                )
            )

    except HistoryError as error:

        _flash_error(
            str(error)
        )

        return redirect(
            url_for("history.index")
        )

    except SQLAlchemyError:

        db.session.rollback()

        current_app.logger.error(
            "Unable to load email history"
        )

        abort(503)

    return _render(

        "history/index.html",

        form=form,

        filters=filters,

        history_page=history_page,

        statistics=statistics,

        query_params=filters.to_query(),

    )


# ---------------------------
# Email details
# ---------------------------

@history_bp.get(
    "/<uuid:message_id>"
)
@limiter.limit("60 per minute")
def detail(
    message_id: uuid.UUID,
):

    locale, _ = _get_translations()

    try:

        if _is_preview():

            message = (
                HistoryService.get_preview_message(
                    message_id,
                    locale,
                )
            )

        else:

            message = (
                HistoryService.get_message(
                    _get_user_id(),
                    message_id,
                )
            )

    except HistoryError:

        abort(404)

    except SQLAlchemyError:

        db.session.rollback()

        current_app.logger.error(
            "Unable to load email details"
        )

        abort(503)

    return _render(

        "history/detail.html",

        message=message,

    )


# ---------------------------
# Response security
# ---------------------------

@history_bp.after_request
def protect_history_response(
    response,
):

    response.headers[
        "Cache-Control"
    ] = "no-store, private, max-age=0"

    response.headers[
        "Pragma"
    ] = "no-cache"

    response.headers[
        "Referrer-Policy"
    ] = "no-referrer"

    response.headers[
        "X-Content-Type-Options"
    ] = "nosniff"

    response.headers[
        "X-Robots-Tag"
    ] = "noindex, nofollow"

    return response