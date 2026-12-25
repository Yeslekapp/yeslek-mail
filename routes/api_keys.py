from __future__ import annotations

import json
import uuid

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from flask_login import current_user

from extensions import limiter

from forms.api_key import (
    APIKeyForm,
    RevokeAPIKeyForm,
)

from services.api_key_service import (
    APIKeyService,
    APIKeyError,
)


# ---------------------------
# API keys blueprint
# ---------------------------

api_keys_bp = Blueprint(

    "api_keys",

    __name__,

    url_prefix="/api-keys",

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
# Route protection
# ---------------------------

@api_keys_bp.before_request
def protect_api_keys():

    if _is_preview():

        if (

            not current_app.debug

            or current_app.config.get(
                "APP_ENV"
            ) != "development"

            or request.remote_addr not in (

                "127.0.0.1",

                "::1",

            )

        ):

            abort(404)

        if session.get("preview_verified") is not True:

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
# Current user ID
# ---------------------------

def _get_user_id() -> uuid.UUID:

    try:

        return uuid.UUID(
            str(current_user.get_id())
        )

    except (ValueError, TypeError):

        abort(403)


# ---------------------------
# Translations
# ---------------------------

def _get_translations() -> tuple[str, dict[str, Any]]:

    locale = session.get("lang", "fr")

    if locale not in ("fr", "en"):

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

        translations = json.load(file)

    return locale, translations


# ---------------------------
# Account initial
# ---------------------------

def _get_account_initial(
    is_preview: bool,
) -> str:

    if is_preview:

        return "A"

    if current_user.is_authenticated:

        name = (

            getattr(current_user, "full_name", "")

            or getattr(current_user, "email", "")

            or ""

        ).strip()

        if name:

            return name[0].upper()

    return "A"


# ---------------------------
# Preview API keys
# ---------------------------

def _preview_keys() -> list[SimpleNamespace]:

    now = datetime.now(timezone.utc)

    return [

        SimpleNamespace(

            id=uuid.UUID(
                "00000000-0000-4000-8000-000000000001"
            ),

            name="Yeslek Production",

            masked_key="yl_live_demo••••••••••••",

            scope="emails:all",

            is_active=True,

            is_revoked=False,

            is_expired=False,

            created_at=now,

            last_used_at=now,

            expires_at=None,

        ),

        SimpleNamespace(

            id=uuid.UUID(
                "00000000-0000-4000-8000-000000000002"
            ),

            name="Yeslek Test",

            masked_key="yl_test_demo••••••••••••",

            scope="emails:send",

            is_active=True,

            is_revoked=False,

            is_expired=False,

            created_at=now,

            last_used_at=None,

            expires_at=None,

        ),

        SimpleNamespace(

            id=uuid.UUID(
                "00000000-0000-4000-8000-000000000003"
            ),

            name="Demo 03",

            masked_key="yl_test_old••••••••••••",

            scope="emails:read",

            is_active=False,

            is_revoked=True,

            is_expired=False,

            created_at=now,

            last_used_at=None,

            expires_at=None,

        ),

    ]


# ---------------------------
# Render template
# ---------------------------

def _render(
    template: str,
    **context: Any,
):

    locale, translations = _get_translations()

    is_preview = _is_preview()

    return render_template(

        template,

        dashboard_locale=locale,

        dashboard_text=translations["dashboard"],

        api_text=translations["api_keys"],

        preview_mode=is_preview,

        is_preview=is_preview,

        active_menu="api_keys",

        home_url=url_for(

            "dashboard.preview"

            if is_preview

            else "dashboard.index"

        ),

        account_initial=_get_account_initial(
            is_preview
        ),

        **context,

    )


# ---------------------------
# Flash error
# ---------------------------

def _flash_error(error: str) -> None:

    _, translations = _get_translations()

    errors = translations["api_keys"]["errors"]

    flash(

        errors.get(

            error,

            errors["operation_failed"],

        ),

        "error",

    )


# ---------------------------
# API keys list
# ---------------------------

@api_keys_bp.get("")
@api_keys_bp.get("/")
def index():

    if _is_preview():

        keys = _preview_keys()

    else:

        keys = APIKeyService.list_keys(

            _get_user_id()

        )

    return _render(

        "api_keys/index.html",

        keys=keys,

        total_keys=len(keys),

        active_keys=sum(

            key.is_active for key in keys

        ),

        revoked_keys=sum(

            key.is_revoked for key in keys

        ),

        revoke_form=RevokeAPIKeyForm(),

    )


# ---------------------------
# Create API key
# ---------------------------

@api_keys_bp.route(
    "/create",
    methods=["GET", "POST"],
)
@limiter.limit(
    "5 per minute",
    methods=["POST"],
)
def create():

    form = APIKeyForm()

    if form.validate_on_submit():

        try:

            result = APIKeyService.create_key(

                user_id=_get_user_id(),

                name=form.name.data,

                scope=form.scope.data,

                expiration_days=form.expiration_days.data,

            )

        except APIKeyError as exc:

            _flash_error(str(exc))

        else:

            # ---------------------------
            # Display secret only once
            # ---------------------------

            response = make_response(

                _render(

                    "api_keys/created.html",

                    api_key=result.api_key,

                    secret=result.secret,

                ),

                201,

            )

            response.headers["Cache-Control"] = (
                "no-store, private, max-age=0"
            )

            response.headers["Pragma"] = "no-cache"

            response.headers["Referrer-Policy"] = (
                "no-referrer"
            )

            return response

    elif request.method == "POST":

        displayed_errors = set()

        for messages in form.errors.values():

            for message in messages:

                if message not in displayed_errors:

                    _flash_error(message)

                    displayed_errors.add(message)

    return _render(

        "api_keys/create.html",

        form=form,

    )


# ---------------------------
# Revoke API key
# ---------------------------

@api_keys_bp.post("/<uuid:key_id>/revoke")
@limiter.limit("5 per minute")
def revoke(
    key_id: uuid.UUID,
):

    form = RevokeAPIKeyForm()

    if not form.validate_on_submit():

        abort(400)

    try:

        APIKeyService.revoke_key(

            key_id=key_id,

            user_id=_get_user_id(),

        )

    except APIKeyError as exc:

        if str(exc) == "key_not_found":

            abort(404)

        _flash_error(str(exc))

    else:

        _, translations = _get_translations()

        flash(

            translations["api_keys"]["revoked_success"],

            "success",

        )

    return redirect(

        url_for("api_keys.index"),

        code=303,

    )


# ---------------------------
# Cache protection
# ---------------------------

@api_keys_bp.after_request
def prevent_cache(response):

    response.headers["Cache-Control"] = (
        "no-store, private, max-age=0"
    )

    response.headers["Pragma"] = "no-cache"

    response.headers["Referrer-Policy"] = "no-referrer"

    return response