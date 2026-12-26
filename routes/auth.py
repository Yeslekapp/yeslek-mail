from __future__ import annotations

import json
import time
import uuid

from pathlib import Path
from typing import Any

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
    login_user,
    logout_user,
)

from flask_wtf import FlaskForm

from extensions import limiter

from forms.auth import (
    LoginForm,
    OTPForm,
    ResendOTPForm,
)

from services.otp_service import (
    OTPService,
    OTPUnavailable,
)

from services.private_login_service import (
    PrivateLoginService,
    PrivateLoginUnavailable,
)

from services.session_service import (
    SessionService,
)

from services.settings_service import (
    SettingsError,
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
# Protect real authentication
# ---------------------------

@auth_bp.before_request
def protect_auth() -> None:

    if current_app.config.get(
        "PREVIEW_ONLY",
        False,
    ):

        abort(404)


# ---------------------------
# Authentication translations
# ---------------------------

def _get_translations() -> tuple[str, dict[str, Any]]:

    default_locale = current_app.config.get(

        "DEFAULT_LANGUAGE",

        "fr",

    )

    supported_locales = current_app.config.get(

        "SUPPORTED_LANGUAGES",

        ("fr", "en"),

    )

    locale = session.get(

        "lang",

        default_locale,

    )

    if locale not in supported_locales:

        locale = default_locale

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

    return locale, translations["auth"]


# ---------------------------
# Mask email
# ---------------------------

def _mask_email(email: str) -> str:

    local_part, separator, domain = email.rpartition(
        "@"
    )

    if not separator or not local_part or not domain:

        return "***"

    return f"{local_part[:1]}***@{domain}"


# ---------------------------
# Client IP
# ---------------------------

def _get_ip() -> str:

    return request.remote_addr or "unknown"


# ---------------------------
# Clear pending authentication
# ---------------------------

def _clear_pending() -> None:

    session.pop("otp_challenge_id", None)

    session.pop("otp_masked_email", None)

    session.pop("otp_issued_at", None)

    session.pop("private_login_email", None)


# ---------------------------
# Get private login email
# ---------------------------

def _get_private_email() -> str | None:

    value = session.get(
        "private_login_email"
    )

    if not isinstance(value, str):

        return None

    value = value.strip().lower()

    if not value:

        return None

    return value


# ---------------------------
# Get pending challenge
# ---------------------------

def _get_challenge() -> uuid.UUID | None:

    value = session.get(
        "otp_challenge_id"
    )

    if not value:

        return None

    try:

        return uuid.UUID(
            str(value)
        )

    except (
        ValueError,
        TypeError,
        AttributeError,
    ):

        return None


# ---------------------------
# Get challenge issue time
# ---------------------------

def _get_issued_at() -> int | None:

    value = session.get(
        "otp_issued_at"
    )

    if type(value) is not int:

        return None

    now = int(time.time())

    if value <= 0 or value > now:

        return None

    return value


# ---------------------------
# Check challenge expiration
# ---------------------------

def _is_challenge_expired() -> bool:

    issued_at = _get_issued_at()

    if issued_at is None:

        return True

    expiration = int(

        current_app.config[
            "OTP_EXPIRATION_SECONDS"
        ]

    )

    elapsed = int(time.time()) - issued_at

    return elapsed >= expiration


# ---------------------------
# Resend countdown
# ---------------------------

def _get_resend_wait() -> int:

    if _get_private_email() is not None:

        return 0

    issued_at = _get_issued_at()

    if issued_at is None:

        return 0

    elapsed = int(time.time()) - issued_at

    resend_seconds = int(

        current_app.config[
            "OTP_RESEND_SECONDS"
        ]

    )

    return max(

        0,

        resend_seconds - elapsed,

    )


# ---------------------------
# Form errors
# ---------------------------

def _flash_form_errors(
    form: FlaskForm,
    translations: dict[str, Any],
) -> None:

    errors = translations.get(

        "errors",

        {},

    )

    fallback = translations[
        "invalid_form"
    ]

    displayed_messages: set[str] = set()

    for messages in form.errors.values():

        for message in messages:

            translated_message = errors.get(

                message,

                fallback,

            )

            if translated_message in displayed_messages:

                continue

            displayed_messages.add(
                translated_message
            )

            flash(

                translated_message,

                "error",

            )


# ---------------------------
# Store pending challenge
# ---------------------------

def _store_pending(
    challenge_id: uuid.UUID,
    email: str,
) -> None:

    session["otp_challenge_id"] = str(
        challenge_id
    )

    session["otp_masked_email"] = _mask_email(
        email
    )

    session["otp_issued_at"] = int(
        time.time()
    )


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

    # ---------------------------
    # Already authenticated
    # ---------------------------

    if current_user.is_authenticated:

        return redirect(
            url_for("dashboard.index")
        )

    locale, translations = _get_translations()

    # ---------------------------
    # Reset previous challenge
    # ---------------------------

    _clear_pending()

    form = LoginForm()

    # ---------------------------
    # Validate login form
    # ---------------------------

    if form.validate_on_submit():

        email = form.email.data

        # ---------------------------
        # Private administrator login
        # ---------------------------

        if PrivateLoginService.matches_email(email):

            session["private_login_email"] = (
                email.strip().lower()
            )

            _store_pending(

                challenge_id=uuid.uuid4(),

                email=email,

            )

            return redirect(

                url_for("auth.otp"),

                code=303,

            )

        # ---------------------------
        # Request normal OTP
        # ---------------------------

        try:

            challenge_id = OTPService.issue(

                email=email,

                ip_address=_get_ip(),

            )

        except OTPUnavailable:

            flash(

                translations["otp_unavailable"],

                "error",

            )

        else:

            # ---------------------------
            # Store pending challenge
            # ---------------------------

            _store_pending(

                challenge_id=challenge_id,

                email=email,

            )

            return redirect(

                url_for("auth.otp"),

                code=303,

            )

    elif request.method == "POST":

        _flash_form_errors(

            form,

            translations,

        )

    # ---------------------------
    # Render login page
    # ---------------------------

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
    "20 per minute; 100 per hour",
    methods=["POST"],
)
def otp():

    # ---------------------------
    # Already authenticated
    # ---------------------------

    if current_user.is_authenticated:

        return redirect(
            url_for("dashboard.index")
        )

    locale, translations = _get_translations()

    challenge_id = _get_challenge()

    issued_at = _get_issued_at()

    private_email = _get_private_email()

    private_login = private_email is not None

    # ---------------------------
    # Validate pending challenge
    # ---------------------------

    if challenge_id is None or issued_at is None:

        _clear_pending()

        return redirect(
            url_for("auth.login")
        )

    # ---------------------------
    # Validate private login
    # ---------------------------

    if (
        private_email is not None
        and not PrivateLoginService.matches_email(
            private_email
        )
    ):

        _clear_pending()

        return redirect(

            url_for("auth.login"),

            code=303,

        )

    # ---------------------------
    # Check challenge expiration
    # ---------------------------

    if _is_challenge_expired():

        _clear_pending()

        flash(

            translations["code_expired"],

            "error",

        )

        return redirect(
            url_for("auth.login")
        )

    form = OTPForm()

    # ---------------------------
    # Validate verification form
    # ---------------------------

    if form.validate_on_submit():

        try:

            # ---------------------------
            # Verify private code
            # ---------------------------

            if private_email is not None:

                user = PrivateLoginService.verify(

                    email=private_email,

                    code=form.code.data,

                )

            # ---------------------------
            # Verify normal OTP
            # ---------------------------

            else:

                user = OTPService.verify(

                    challenge_id=challenge_id,

                    code=form.code.data,

                )

        except (
            OTPUnavailable,
            PrivateLoginUnavailable,
        ):

            flash(

                translations["otp_unavailable"],

                "error",

            )

        else:

            # ---------------------------
            # Validate verification result
            # ---------------------------

            if user is None:

                flash(

                    translations["code_incorrect"],

                    "error",

                )

            elif (
                not user.is_active
                or not user.is_email_verified
            ):

                _clear_pending()

                flash(

                    translations["code_incorrect"],

                    "error",

                )

                return redirect(
                    url_for("auth.login")
                )

            else:

                # ---------------------------
                # Preserve user information
                # ---------------------------

                user_id = user.id

                user_locale = user.locale

                supported_locales = current_app.config.get(

                    "SUPPORTED_LANGUAGES",

                    ("fr", "en"),

                )

                default_locale = current_app.config.get(

                    "DEFAULT_LANGUAGE",

                    "fr",

                )

                # ---------------------------
                # Clear previous session
                # ---------------------------

                session.clear()

                # ---------------------------
                # Authenticate user
                # ---------------------------

                authenticated = login_user(

                    user,

                    remember=False,

                    fresh=True,

                )

                if not authenticated:

                    session.clear()

                    flash(

                        translations["code_incorrect"],

                        "error",

                    )

                    return redirect(
                        url_for("auth.login")
                    )

                # ---------------------------
                # Register secure session
                # ---------------------------

                try:

                    SessionService.create(
                        user_id
                    )

                except SettingsError:

                    logout_user()

                    session.clear()

                    flash(

                        translations["otp_unavailable"],

                        "error",

                    )

                    return redirect(

                        url_for("auth.login"),

                        code=303,

                    )

                # ---------------------------
                # Configure session
                # ---------------------------

                session.permanent = True

                session["lang"] = (

                    user_locale

                    if user_locale in supported_locales

                    else default_locale

                )

                # ---------------------------
                # Redirect to dashboard
                # ---------------------------

                return redirect(

                    url_for("dashboard.index"),

                    code=303,

                )

    elif request.method == "POST":

        _flash_form_errors(

            form,

            translations,

        )

    # ---------------------------
    # Render OTP page
    # ---------------------------

    return render_template(

        "auth/otp.html",

        auth_locale=locale,

        auth_text=translations,

        masked_email=session.get(

            "otp_masked_email",

            "",

        ),

        resend_wait=_get_resend_wait(),

        private_login=private_login,

    )


# ---------------------------
# Resend OTP
# ---------------------------

@auth_bp.post("/resend-otp")
@limiter.limit(
    "5 per minute; 20 per hour"
)
def resend_otp():

    # ---------------------------
    # Already authenticated
    # ---------------------------

    if current_user.is_authenticated:

        return redirect(
            url_for("dashboard.index")
        )

    # ---------------------------
    # Disable private code resend
    # ---------------------------

    if _get_private_email() is not None:

        abort(403)

    locale, translations = _get_translations()

    challenge_id = _get_challenge()

    # ---------------------------
    # Validate pending challenge
    # ---------------------------

    if challenge_id is None:

        _clear_pending()

        return redirect(
            url_for("auth.login")
        )

    # ---------------------------
    # Validate CSRF form
    # ---------------------------

    form = ResendOTPForm()

    if not form.validate_on_submit():

        abort(400)

    # ---------------------------
    # Check challenge expiration
    # ---------------------------

    if _is_challenge_expired():

        _clear_pending()

        flash(

            translations["code_expired"],

            "error",

        )

        return redirect(

            url_for("auth.login"),

            code=303,

        )

    # ---------------------------
    # Enforce resend cooldown
    # ---------------------------

    if _get_resend_wait() > 0:

        flash(

            translations["resend_wait_error"],

            "error",

        )

        return redirect(

            url_for("auth.otp"),

            code=303,

        )

    # ---------------------------
    # Request new OTP
    # ---------------------------

    try:

        new_challenge = OTPService.resend(

            challenge_id=challenge_id,

            ip_address=_get_ip(),

        )

    except OTPUnavailable:

        flash(

            translations["otp_unavailable"],

            "error",

        )

    else:

        # ---------------------------
        # Update pending challenge
        # ---------------------------

        session["otp_challenge_id"] = str(
            new_challenge
        )

        session["otp_issued_at"] = int(
            time.time()
        )

    # ---------------------------
    # Return to OTP verification
    # ---------------------------

    return redirect(

        url_for("auth.otp"),

        code=303,

    )


# ---------------------------
# Authentication response
# ---------------------------

@auth_bp.after_request
def protect_auth_response(response):

    response.headers[
        "Cache-Control"
    ] = "no-store, private"

    response.headers[
        "Pragma"
    ] = "no-cache"

    response.headers[
        "Referrer-Policy"
    ] = "no-referrer"

    return response