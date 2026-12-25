from __future__ import annotations

import json
import uuid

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

from flask_login import current_user

from extensions import limiter

from forms.email import ComposeEmailForm

from repositories.email_repository import EmailRepository

from services.email_send_service import (
    EmailSendService,
    EmailSendError,
)

from services.attachment_service import (
    AttachmentService,
    AttachmentError,
)


# ---------------------------
# Emails blueprint
# ---------------------------

emails_bp = Blueprint(
    "emails",
    __name__,
    url_prefix="/emails",
)


# ---------------------------
# Preview mode
# ---------------------------

def _is_preview() -> bool:

    return bool(
        current_app.config.get("PREVIEW_ONLY")
    )


# ---------------------------
# Protect routes
# ---------------------------

@emails_bp.before_request
def protect_emails():

    if _is_preview():

        if (
            not current_app.debug
            or current_app.config.get("APP_ENV")
            != "development"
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


# ---------------------------
# User ID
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

def _translations():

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

        return locale, json.load(file)


# ---------------------------
# Render email page
# ---------------------------

def _render(template: str, **context):

    locale, translations = _translations()

    preview = _is_preview()

    account_initial = "A"

    if not preview:

        name = (
            current_user.full_name
            or current_user.email
            or "A"
        )

        account_initial = name[0].upper()

    return render_template(

        template,

        dashboard_locale=locale,

        dashboard_text=translations["dashboard"],

        email_text=translations["emails"],

        preview_mode=preview,

        is_preview=preview,

        active_menu="send_email",

        home_url=url_for(
            "dashboard.preview"
            if preview
            else "dashboard.index"
        ),

        account_initial=account_initial,

        **context,

    )


# ---------------------------
# Flash error
# ---------------------------

def _flash_error(code: str):

    _, translations = _translations()

    errors = translations["emails"]["errors"]

    flash(
        errors.get(
            code,
            errors["operation_failed"],
        ),
        "error",
    )


# ---------------------------
# Compose email
# ---------------------------

@emails_bp.route(
    "/compose",
    methods=["GET", "POST"],
)
@limiter.limit(
    "5 per minute",
    methods=["POST"],
)
@limiter.limit(
    "30 per hour",
    methods=["POST"],
)
def compose():

    form = ComposeEmailForm()

    if _is_preview():

        domains = ["example.com"]

    else:

        domains = [
            domain.name
            for domain in EmailSendService.get_domains(
                _get_user_id()
            )
        ]

    if request.method == "GET":

        form.idempotency_key.data = uuid.uuid4().hex

        if _is_preview():

            form.sender_email.data = "contact@example.com"

    elif form.validate_on_submit():

        try:

            attachments = AttachmentService.prepare(
                form.attachments.data or []
            )

            values = {

                "sender_email": form.sender_email.data,

                "sender_name": form.sender_name.data or "",

                "recipients": form.recipients.data,

                "cc": form.cc.data,

                "bcc": form.bcc.data,

                "reply_to": form.reply_to.data or "",

                "subject": form.subject.data,

                "text_body": (
                    form.body.data
                    if form.body_format.data == "text"
                    else ""
                ),

                "html_body": (
                    form.body.data
                    if form.body_format.data == "html"
                    else ""
                ),

            }

            message = EmailSendService.create_message(

                user_id=_get_user_id(),

                idempotency_key=form.idempotency_key.data,

                source="web",

                values=values,

                attachments=attachments,

            )

        except (EmailSendError, AttachmentError) as exc:

            _flash_error(str(exc))

        else:

            return redirect(
                url_for(
                    "emails.success",
                    message_id=message.id,
                ),
                code=303,
            )

    elif request.method == "POST":

        errors = set()

        for messages in form.errors.values():

            for message in messages:

                if message not in errors:

                    _flash_error(message)

                    errors.add(message)

    return _render(

        "emails/compose.html",

        form=form,

        domains=domains,

    )


# ---------------------------
# Email submission result
# ---------------------------

@emails_bp.get("/<uuid:message_id>/success")
def success(message_id: uuid.UUID):

    if _is_preview():

        abort(404)

    message = EmailRepository.get_owned(
        message_id,
        _get_user_id(),
    )

    if message is None:

        abort(404)

    return _render(

        "emails/success.html",

        message=message,

    )


# ---------------------------
# Cache protection
# ---------------------------

@emails_bp.after_request
def prevent_cache(response):

    response.headers["Cache-Control"] = (
        "no-store, private, max-age=0"
    )

    response.headers["Referrer-Policy"] = (
        "no-referrer"
    )

    return response