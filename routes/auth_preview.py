from __future__ import annotations

import json
import time

from pathlib import Path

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

from extensions import limiter

from forms.auth import (
    LoginForm,
    OTPForm,
    ResendOTPForm,
)


# ---------------------------
# Authentication blueprint
# ---------------------------

auth_bp = Blueprint(

    "auth",

    __name__,

    url_prefix="/auth",

)


# ---------------------------
# Preview protection
# ---------------------------

@auth_bp.before_request
def protect_preview():

    if not (

        current_app.config["PREVIEW_ONLY"]

        and current_app.config["APP_ENV"] == "development"

        and current_app.debug

        and request.remote_addr in (
            "127.0.0.1",
            "::1",
        )

    ):

        abort(404)


# ---------------------------
# Load translations
# ---------------------------

def _get_translations():

    locale = session.get("lang", "fr")

    if locale not in ("fr", "en"):

        locale = "fr"

    path = (

        Path(current_app.root_path)

        / "l10n"

        / f"{locale}.json"

    )

    with path.open("r", encoding="utf-8") as file:

        translations = json.load(file)

    return locale, translations["auth"]


# ---------------------------
# Clear preview session
# ---------------------------

def _clear_pending():

    session.pop("preview_email", None)

    session.pop("preview_issued_at", None)

    session.pop("preview_attempts", None)


# ---------------------------
# Login
# ---------------------------

@auth_bp.route(
    "/login",
    methods=["GET", "POST"],
)
@limiter.limit(
    "10 per minute",
    methods=["POST"],
)
def login():

    locale, translations = _get_translations()

    session.pop("preview_verified", None)

    _clear_pending()

    form = LoginForm()

    if form.validate_on_submit():

        session["preview_email"] = form.email.data

        session["preview_issued_at"] = int(
            time.time()
        )

        session["preview_attempts"] = 0

        return redirect(

            url_for("auth.otp"),

            code=303,

        )

    if request.method == "POST":

        flash(

            translations.get("invalid_form", ""),

            "error",

        )

    return render_template(

        "auth/login.html",

        auth_locale=locale,

        auth_text=translations,

        email=form.email.data or "",

    )


# ---------------------------
# OTP verification
# ---------------------------

@auth_bp.route(
    "/otp",
    methods=["GET", "POST"],
)
@limiter.limit(
    "20 per minute",
    methods=["POST"],
)
def otp():

    locale, translations = _get_translations()

    email = session.get("preview_email")

    issued_at = session.get("preview_issued_at")

    if not email or issued_at is None:

        return redirect(
            url_for("auth.login")
        )

    now = int(time.time())

    expiration = current_app.config[
        "OTP_EXPIRATION_SECONDS"
    ]

    max_attempts = current_app.config[
        "OTP_MAX_ATTEMPTS"
    ]

    attempts = session.get(
        "preview_attempts",
        0,
    )

    if now - issued_at >= expiration:

        _clear_pending()

        flash(

            translations.get("code_expired", ""),

            "error",

        )

        return redirect(
            url_for("auth.login")
        )

    if attempts >= max_attempts:

        _clear_pending()

        return redirect(
            url_for("auth.login")
        )

    form = OTPForm()

    if form.validate_on_submit():

        # ---------------------------
        # Demo OTP only
        # ---------------------------

        if form.code.data == "1234":

            _clear_pending()

            session["preview_verified"] = True

            return redirect(

                url_for("dashboard.preview"),

                code=303,

            )

        attempts += 1

        session["preview_attempts"] = attempts

        if attempts >= max_attempts:

            _clear_pending()

            flash(

                translations.get(
                    "too_many_attempts",
                    "",
                ),

                "error",

            )

            return redirect(
                url_for("auth.login")
            )

        flash(

            translations.get("code_incorrect", ""),

            "error",

        )

    elif request.method == "POST":

        flash(

            translations.get("invalid_form", ""),

            "error",

        )

    # ---------------------------
    # Mask email
    # ---------------------------

    local_part, domain = email.rsplit("@", 1)

    masked_email = (
        f"{local_part[:1]}***@{domain}"
    )

    # ---------------------------
    # Resend countdown
    # ---------------------------

    resend_wait = max(

        0,

        current_app.config["OTP_RESEND_SECONDS"]

        - (now - issued_at),

    )

    return render_template(

        "auth/otp.html",

        auth_locale=locale,

        auth_text=translations,

        masked_email=masked_email,

        resend_wait=resend_wait,

    )


# ---------------------------
# Resend OTP
# ---------------------------

@auth_bp.post("/resend-otp")
@limiter.limit("5 per minute")
def resend_otp():

    locale, translations = _get_translations()

    if not session.get("preview_email"):

        return redirect(
            url_for("auth.login")
        )

    form = ResendOTPForm()

    if not form.validate_on_submit():

        abort(400)

    issued_at = session.get(
        "preview_issued_at",
        0,
    )

    now = int(time.time())

    if (

        now - issued_at

        >= current_app.config[
            "OTP_EXPIRATION_SECONDS"
        ]

    ):

        _clear_pending()

        return redirect(
            url_for("auth.login")
        )

    if (

        now - issued_at

        < current_app.config[
            "OTP_RESEND_SECONDS"
        ]

    ):

        flash(

            translations.get(
                "resend_wait_error",
                "",
            ),

            "error",

        )

    else:

        session["preview_issued_at"] = now

    return redirect(

        url_for("auth.otp"),

        code=303,

    )