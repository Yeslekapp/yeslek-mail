from __future__ import annotations

import io
import json
import uuid

from pathlib import Path
from ipaddress import ip_address
from types import SimpleNamespace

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

from forms.settings import (
    ProfileForm,
    PreferencesForm,
    NotificationsForm,
    SettingsActionForm,
    DeletionConfirmForm,
)

from services.settings_service import (
    SettingsService,
    SettingsError,
)

from services.session_service import SessionService
from services.privacy_service import PrivacyService

from services.account_deletion_service import (
    AccountDeletionService,
)

from repositories.session_repository import (
    SessionRepository,
)

from repositories.security_event_repository import (
    SecurityEventRepository,
)

from repositories.account_deletion_repository import (
    AccountDeletionRepository,
)


# ---------------------------
# Settings blueprint
# ---------------------------

settings_bp = Blueprint(
    "settings",
    __name__,
    url_prefix="/settings",
)


# ---------------------------
# Route protection
# ---------------------------

@settings_bp.before_request
def protect_settings():

    if current_app.config.get("PREVIEW_ONLY"):

        try:

            local = ip_address(
                request.remote_addr or ""
            ).is_loopback

        except ValueError:

            local = False

        if (
            not current_app.debug
            or current_app.config.get("APP_ENV") != "development"
            or not local
        ):

            abort(403)

        if session.get("preview_verified") is not True:

            return redirect(url_for("auth.login"))

        if request.method not in ("GET", "HEAD"):

            abort(403)

        return None

    if not current_user.is_authenticated:

        return redirect(url_for("auth.login"))

    if (
        not current_user.is_active
        or not current_user.is_email_verified
    ):

        abort(403)

    return None


# ---------------------------
# Current account
# ---------------------------

def get_user_id() -> uuid.UUID:

    try:

        return uuid.UUID(str(current_user.get_id()))

    except (ValueError, TypeError):

        abort(401)


# ---------------------------
# Translations
# ---------------------------

def get_translations():

    locale = session.get("lang", "fr")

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
# Render settings
# ---------------------------

def render_settings(
    template: str = "settings/index.html",
    section: str = "profile",
):

    locale, translations = get_translations()

    preview = bool(
        current_app.config.get("PREVIEW_ONLY")
    )

    if preview:

        account = SimpleNamespace(
            full_name="Yeslek Demo",
            email="contact@example.com",
            locale=locale,
            is_email_verified=True,
        )

        preferences = SettingsService.defaults()

        sessions = []
        events = []
        deletion = None
        current_hash = None

    else:

        user_id = get_user_id()

        account = current_user

        preferences = SettingsService.get(user_id)

        sessions = SessionRepository.list_active(user_id)

        events = SecurityEventRepository.list_by_user(user_id)

        deletion = AccountDeletionRepository.get(user_id)

        current_hash = SessionService.current_hash()

    return render_template(
        template,
        dashboard_locale=locale,
        dashboard_text=translations["dashboard"],
        settings_text=translations["settings"],
        active_menu="settings",
        active_section=section,
        account=account,
        preferences=preferences,
        active_sessions=sessions,
        security_events=events,
        deletion_request=deletion,
        current_session_hash=current_hash,
        profile_form=ProfileForm(obj=account),
        preferences_form=PreferencesForm(
            locale=account.locale,
            timezone=preferences.timezone,
        ),
        notifications_form=NotificationsForm(
            obj=preferences
        ),
        action_form=SettingsActionForm(),
        deletion_form=DeletionConfirmForm(),
        is_preview=preview,
        preview_mode=preview,
        account_initial=(
            account.full_name.strip()[:1].upper()
            or "A"
        ),
        home_url=url_for(
            "dashboard.preview"
            if preview
            else "dashboard.index"
        ),
    )


# ---------------------------
# Feedback messages
# ---------------------------

def notify(
    key: str,
    category: str = "success",
):

    _, translations = get_translations()

    text = translations["settings"]

    message = text.get(
        key,
        text["errors"].get(
            key,
            text["errors"]["operation_failed"],
        ),
    )

    flash(message, category)


# ---------------------------
# Redirect helpers
# ---------------------------

def back(section: str = "profile"):

    return redirect(
        url_for("settings.index", section=section),
        code=303,
    )


def validate_action():

    if not SettingsActionForm().validate_on_submit():

        abort(400)


# ---------------------------
# Settings dashboard
# ---------------------------

@settings_bp.get("")
@settings_bp.get("/")
@limiter.limit("60 per minute")
def index():

    section = request.args.get(
        "section",
        "profile",
    )

    if section not in (
        "profile",
        "security",
        "sessions",
        "preferences",
        "notifications",
        "privacy",
    ):

        abort(404)

    return render_settings(section=section)


# ---------------------------
# Update profile
# ---------------------------

@settings_bp.post("/profile")
@limiter.limit("10 per minute")
def profile():

    form = ProfileForm()

    if not form.validate_on_submit():

        notify("invalid_form", "error")

        return back()

    try:

        SettingsService.update_profile(
            get_user_id(),
            form.full_name.data,
        )

        notify("saved")

    except SettingsError as error:

        notify(str(error), "error")

    return back()


# ---------------------------
# Update preferences
# ---------------------------

@settings_bp.post("/preferences")
@limiter.limit("10 per minute")
def preferences():

    form = PreferencesForm()

    if not form.validate_on_submit():

        notify("invalid_form", "error")

        return back("preferences")

    try:

        SettingsService.update_preferences(
            get_user_id(),
            form.locale.data,
            form.timezone.data,
        )

        session["lang"] = form.locale.data

        notify("saved")

    except SettingsError as error:

        notify(str(error), "error")

    return back("preferences")


# ---------------------------
# Update notifications
# ---------------------------

@settings_bp.post("/notifications")
@limiter.limit("10 per minute")
def notifications():

    form = NotificationsForm()

    if not form.validate_on_submit():

        notify("invalid_form", "error")

        return back("notifications")

    try:

        SettingsService.update_notifications(
            get_user_id(),
            form.activity_notifications.data,
            form.marketing_notifications.data,
        )

        notify("saved")

    except SettingsError as error:

        notify(str(error), "error")

    return back("notifications")


# ---------------------------
# Security page
# ---------------------------

@settings_bp.get("/security")
@limiter.limit("60 per minute")
def security():

    return render_settings(section="security")


# ---------------------------
# Sessions page
# ---------------------------

@settings_bp.get("/sessions")
@limiter.limit("60 per minute")
def sessions():

    return render_settings(section="sessions")


# ---------------------------
# Revoke session
# ---------------------------

@settings_bp.post("/sessions/<uuid:session_id>/revoke")
@limiter.limit("10 per minute")
def revoke_session(session_id: uuid.UUID):

    validate_action()

    try:

        SessionService.revoke(
            get_user_id(),
            session_id,
        )

        notify("session_revoked")

    except SettingsError as error:

        notify(str(error), "error")

    return back("sessions")


# ---------------------------
# Revoke other sessions
# ---------------------------

@settings_bp.post("/sessions/revoke-all")
@limiter.limit("5 per minute")
def revoke_all_sessions():

    validate_action()

    try:

        SessionService.revoke_others(get_user_id())

        notify("sessions_revoked")

    except SettingsError as error:

        notify(str(error), "error")

    return back("sessions")


# ---------------------------
# Privacy page
# ---------------------------

@settings_bp.get("/privacy")
@limiter.limit("60 per minute")
def privacy():

    return render_settings(section="privacy")


# ---------------------------
# Export account data
# ---------------------------

@settings_bp.post("/privacy/export")
@limiter.limit("3 per hour")
def export_privacy():

    validate_action()

    try:

        content = PrivacyService.export_account(
            get_user_id()
        )

    except SettingsError as error:

        notify(str(error), "error")

        return back("privacy")

    return send_file(
        io.BytesIO(content),
        mimetype="application/json",
        as_attachment=True,
        download_name="yeslek-account-data.json",
        max_age=0,
    )


# ---------------------------
# Request account deletion
# ---------------------------

@settings_bp.post("/account/delete")
@limiter.limit("3 per hour")
def delete_account():

    validate_action()

    try:

        AccountDeletionService.request_deletion(
            get_user_id()
        )

        notify("code_sent")

    except SettingsError as error:

        notify(str(error), "error")

        return back("privacy")

    return redirect(
        url_for("settings.confirm_deletion"),
        code=303,
    )


# ---------------------------
# Confirm account deletion
# ---------------------------

@settings_bp.route(
    "/account/delete/confirm",
    methods=["GET", "POST"],
)
@limiter.limit("10 per minute")
def confirm_deletion():

    if current_app.config.get("PREVIEW_ONLY"):

        abort(403)

    form = DeletionConfirmForm()

    if form.validate_on_submit():

        try:

            confirmed = AccountDeletionService.confirm(
                get_user_id(),
                form.code.data,
            )

            if confirmed:

                notify("deletion_confirmed")

                return back("privacy")

            notify("invalid_code", "error")

        except SettingsError as error:

            notify(str(error), "error")

    elif request.method == "POST":

        notify("invalid_form", "error")

    return render_settings(
        template="settings/confirm_deletion.html",
        section="privacy",
    )


# ---------------------------
# Cancel deletion
# ---------------------------

@settings_bp.post("/account/delete/cancel")
@limiter.limit("5 per minute")
def cancel_deletion():

    validate_action()

    try:

        AccountDeletionService.cancel(get_user_id())

        notify("deletion_cancelled")

    except SettingsError as error:

        notify(str(error), "error")

    return back("privacy")


# ---------------------------
# Response protection
# ---------------------------

@settings_bp.after_request
def protect_response(response):

    response.headers["Cache-Control"] = "no-store, private"

    response.headers["Referrer-Policy"] = "no-referrer"

    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


# ---------------------------
# Database error handler
# ---------------------------

@settings_bp.errorhandler(SQLAlchemyError)
def database_error(error):

    db.session.rollback()

    current_app.logger.error(
        "Settings database operation failed"
    )

    abort(503)