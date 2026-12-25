from __future__ import annotations

import json
import uuid

from pathlib import Path
from types import SimpleNamespace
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

from flask_login import current_user

from extensions import limiter

from forms.domain import (
    DomainForm,
    VerifyDomainForm,
    DeleteDomainForm,
)

from services.domain_service import (
    DomainService,
    DomainError,
)


# ---------------------------
# Domains blueprint
# ---------------------------

domains_bp = Blueprint(

    "domains",

    __name__,

    url_prefix="/domains",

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
# Protect domains routes
# ---------------------------

@domains_bp.before_request
def protect_domains():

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

    # ---------------------------
    # Authentication
    # ---------------------------

    if not current_user.is_authenticated:

        return redirect(
            url_for("auth.login")
        )

    # ---------------------------
    # Account permissions
    # ---------------------------

    if (

        not current_user.is_active

        or not current_user.is_email_verified

    ):

        abort(403)

    return None


# ---------------------------
# Get translations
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
# Current user ID
# ---------------------------

def _get_user_id() -> uuid.UUID:

    if not current_user.is_authenticated:

        abort(403)

    try:

        return uuid.UUID(
            str(current_user.get_id())
        )

    except (ValueError, TypeError):

        abort(403)


# ---------------------------
# Account initial
# ---------------------------

def _get_account_initial(
    dashboard_text: dict[str, Any],
    is_preview: bool,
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

    account_label = dashboard_text.get(
        "account",
        "",
    )

    return account_label[:1].upper() or "A"


# ---------------------------
# Preview domains
# ---------------------------

def _preview_domains() -> list[SimpleNamespace]:

    return [

        SimpleNamespace(

            id=uuid.UUID(
                "00000000-0000-4000-8000-000000000001"
            ),

            name="example.com",

            is_verified=True,

            spf_verified=True,

            dkim_verified=False,

            dmarc_verified=True,

            dns_ready=False,

            verification_name="_yeslek-verification.example.com",

            verification_value="yeslek-verification=demo",

            dkim_name="yeslek._domainkey.example.com",

            dkim_public_key=None,

            dmarc_name="_dmarc.example.com",

            last_checked_at=None,

        ),

        SimpleNamespace(

            id=uuid.UUID(
                "00000000-0000-4000-8000-000000000002"
            ),

            name="example.org",

            is_verified=False,

            spf_verified=False,

            dkim_verified=False,

            dmarc_verified=False,

            dns_ready=False,

            verification_name="_yeslek-verification.example.org",

            verification_value="yeslek-verification=demo",

            dkim_name="yeslek._domainkey.example.org",

            dkim_public_key=None,

            dmarc_name="_dmarc.example.org",

            last_checked_at=None,

        ),

    ]


# ---------------------------
# Render domains template
# ---------------------------

def _render(
    template: str,
    **context: Any,
):

    locale, translations = _get_translations()

    is_preview = _is_preview()

    dashboard_text = translations["dashboard"]

    domain_text = translations["domains"]

    home_url = url_for(

        "dashboard.preview"

        if is_preview

        else "dashboard.index"

    )

    account_initial = _get_account_initial(

        dashboard_text=dashboard_text,

        is_preview=is_preview,

    )

    return render_template(

        template,

        # ---------------------------
        # Language
        # ---------------------------

        locale=locale,

        dashboard_locale=locale,

        # ---------------------------
        # Translations
        # ---------------------------

        dashboard_text=dashboard_text,

        domain_text=domain_text,

        # ---------------------------
        # Preview mode
        # ---------------------------

        preview_mode=is_preview,

        is_preview=is_preview,

        # ---------------------------
        # Dashboard navigation
        # ---------------------------

        active_menu="domains",

        home_url=home_url,

        account_initial=account_initial,

        # ---------------------------
        # Page context
        # ---------------------------

        **context,

    )


# ---------------------------
# Flash domain errors
# ---------------------------

def _flash_error(
    error: str,
) -> None:

    _, translations = _get_translations()

    errors = translations["domains"]["errors"]

    flash(

        errors.get(

            error,

            errors["operation_failed"],

        ),

        "error",

    )


# ---------------------------
# List domains
# ---------------------------

@domains_bp.get("")
@domains_bp.get("/")
def index():

    if _is_preview():

        domains = _preview_domains()

    else:

        domains = DomainService.list_domains(

            _get_user_id()

        )

    total_domains = len(domains)

    verified_domains = sum(

        domain.is_verified

        for domain in domains

    )

    pending_domains = sum(

        not domain.is_verified

        for domain in domains

    )

    return _render(

        "domains/index.html",

        domains=domains,

        total_domains=total_domains,

        verified_domains=verified_domains,

        pending_domains=pending_domains,

    )


# ---------------------------
# Create domain
# ---------------------------

@domains_bp.route(
    "/create",
    methods=["GET", "POST"],
)
@limiter.limit(
    "5 per minute",
    methods=["POST"],
)
def create():

    form = DomainForm()

    if form.validate_on_submit():

        try:

            domain = DomainService.create_domain(

                user_id=_get_user_id(),

                name=form.name.data,

            )

        except DomainError as exc:

            _flash_error(
                str(exc)
            )

        else:

            _, translations = _get_translations()

            flash(

                translations["domains"]["created"],

                "success",

            )

            return redirect(

                url_for(

                    "domains.detail",

                    domain_id=domain.id,

                ),

                code=303,

            )

    elif request.method == "POST":

        displayed_errors: set[str] = set()

        for messages in form.errors.values():

            for message in messages:

                if message not in displayed_errors:

                    _flash_error(message)

                    displayed_errors.add(message)

    return _render(

        "domains/create.html",

        form=form,

    )


# ---------------------------
# Domain detail
# ---------------------------

@domains_bp.get("/<uuid:domain_id>")
def detail(
    domain_id: uuid.UUID,
):

    if _is_preview():

        domain = next(

            (

                item

                for item in _preview_domains()

                if item.id == domain_id

            ),

            None,

        )

        if domain is None:

            abort(404)

    else:

        try:

            domain = DomainService.get_domain(

                domain_id,

                _get_user_id(),

            )

        except DomainError:

            abort(404)

    return _render(

        "domains/detail.html",

        domain=domain,

        verify_form=VerifyDomainForm(),

        delete_form=DeleteDomainForm(),

        spf_include=current_app.config.get(
            "DOMAIN_SPF_INCLUDE"
        ),

    )


# ---------------------------
# Verify domain
# ---------------------------

@domains_bp.post("/<uuid:domain_id>/verify")
@limiter.limit("3 per minute; 20 per hour")
def verify(
    domain_id: uuid.UUID,
):

    form = VerifyDomainForm()

    if not form.validate_on_submit():

        abort(400)

    try:

        domain = DomainService.verify_domain(

            domain_id=domain_id,

            user_id=_get_user_id(),

        )

    except DomainError as exc:

        if str(exc) == "domain_not_found":

            abort(404)

        _flash_error(
            str(exc)
        )

    else:

        _, translations = _get_translations()

        text = translations["domains"]

        flash(

            text["verification_complete"]

            if domain.is_verified

            else text["verification_pending"],

            "success"

            if domain.is_verified

            else "warning",

        )

    return redirect(

        url_for(

            "domains.detail",

            domain_id=domain_id,

        ),

        code=303,

    )


# ---------------------------
# Delete domain
# ---------------------------

@domains_bp.post("/<uuid:domain_id>/delete")
@limiter.limit("5 per minute")
def delete(
    domain_id: uuid.UUID,
):

    form = DeleteDomainForm()

    if not form.validate_on_submit():

        abort(400)

    try:

        DomainService.delete_domain(

            domain_id=domain_id,

            user_id=_get_user_id(),

        )

    except DomainError as exc:

        if str(exc) == "domain_not_found":

            abort(404)

        _flash_error(
            str(exc)
        )

        return redirect(

            url_for(

                "domains.detail",

                domain_id=domain_id,

            ),

            code=303,

        )

    else:

        _, translations = _get_translations()

        flash(

            translations["domains"]["deleted"],

            "success",

        )

    return redirect(

        url_for("domains.index"),

        code=303,

    )