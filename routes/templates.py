from __future__ import annotations

import json
import uuid

from math import ceil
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

from flask_login import current_user

from sqlalchemy.exc import SQLAlchemyError

from extensions import db, limiter

from forms.template import (
    EmailTemplateForm,
    TemplateActionForm,
    TemplatePreviewForm,
)

from services.template_service import (
    TemplateService,
    TemplateError,
)

from services.template_render_service import (
    TemplateRenderService,
    TemplateRenderError,
)


# ---------------------------
# Templates blueprint
# ---------------------------

templates_bp = Blueprint(
    "templates",
    __name__,
    url_prefix="/templates",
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
# Protect template routes
# ---------------------------

@templates_bp.before_request
def protect_templates():

    if _is_preview():

        if (
            not current_app.debug
            or current_app.config.get("APP_ENV")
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
# Authenticated user
# ---------------------------

def _get_user_id() -> uuid.UUID:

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
# Translations
# ---------------------------

def _translations():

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
# Render dashboard page
# ---------------------------

def _render(
    template_name: str,
    **context,
):

    locale, translations = (
        _translations()
    )

    preview = _is_preview()

    account_name = (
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

        template_name,

        locale=locale,

        dashboard_locale=locale,

        dashboard_text=(
            translations["dashboard"]
        ),

        template_text=(
            translations["email_templates"]
        ),

        preview_mode=preview,

        is_preview=preview,

        active_menu="templates",

        home_url=url_for(
            "dashboard.preview"
            if preview
            else "dashboard.index"
        ),

        account_initial=(
            account_name.strip()[:1].upper()
            or "A"
        ),

        **context,

    )


# ---------------------------
# Translated notifications
# ---------------------------

def _flash_error(
    code: str,
) -> None:

    _, translations = (
        _translations()
    )

    errors = translations[
        "email_templates"
    ]["errors"]

    flash(
        errors.get(
            code,
            errors["operation_failed"],
        ),
        "error",
    )


def _flash_success(
    code: str,
) -> None:

    _, translations = (
        _translations()
    )

    flash(
        translations[
            "email_templates"
        ][code],
        "success",
    )


# ---------------------------
# Form values
# ---------------------------

def _form_values(
    form: EmailTemplateForm,
) -> dict:

    return {
        "name": form.name.data or "",
        "description": (
            form.description.data or ""
        ),
        "subject": form.subject.data or "",
        "body": form.body.data or "",
        "body_format": form.body_format.data,
        "is_active": bool(
            form.is_active.data
        ),
    }


# ---------------------------
# Get template
# ---------------------------

def _get_template(
    template_id: uuid.UUID,
):

    if _is_preview():

        _, translations = (
            _translations()
        )

        items = (
            TemplateService.get_preview_templates(
                translations["email_templates"]
            )
        )

        for item in items:

            if item.id == template_id:

                return item

        abort(404)

    try:

        return TemplateService.get_template(
            _get_user_id(),
            template_id,
        )

    except TemplateError:

        abort(404)


# ---------------------------
# Templates list
# ---------------------------

@templates_bp.get("")
@templates_bp.get("/")
@limiter.limit("60 per minute")
def index():

    search = request.args.get(
        "search",
        "",
    ).strip()

    if len(search) > 120:

        abort(400)

    page = request.args.get(
        "page",
        1,
        type=int,
    )

    if not 1 <= page <= 1000:

        abort(400)

    per_page = 12

    if _is_preview():

        _, translations = (
            _translations()
        )

        items = (
            TemplateService.get_preview_templates(
                translations["email_templates"]
            )
        )

        if search:

            items = [
                item
                for item in items
                if search.casefold() in (
                    item.name
                    + " "
                    + item.subject
                ).casefold()
            ]

        total = len(items)

        offset = (
            (page - 1) * per_page
        )

        items = items[
            offset:
            offset + per_page
        ]

    else:

        items, total = (
            TemplateService.list_templates(
                user_id=_get_user_id(),
                search=search,
                page=page,
                per_page=per_page,
            )
        )

    pages = max(
        1,
        ceil(total / per_page),
    )

    if page > pages:

        return redirect(
            url_for(
                "templates.index",
                search=search,
                page=pages,
            )
        )

    return _render(

        "email_templates/index.html",

        templates=items,

        total=total,

        page=page,

        pages=pages,

        search=search,

        action_form=TemplateActionForm(),

    )


# ---------------------------
# Create template
# ---------------------------

@templates_bp.route(
    "/create",
    methods=["GET", "POST"],
)
@limiter.limit(
    "10 per minute",
    methods=["POST"],
)
def create():

    form = EmailTemplateForm()

    if form.validate_on_submit():

        try:

            template = (
                TemplateService.create_template(
                    _get_user_id(),
                    _form_values(form),
                )
            )

            _flash_success(
                "created"
            )

            return redirect(
                url_for(
                    "templates.detail",
                    template_id=template.id,
                ),
                code=303,
            )

        except TemplateError as error:

            _flash_error(
                str(error)
            )

    return _render(
        "email_templates/create.html",
        form=form,
    )


# ---------------------------
# Template details
# ---------------------------

@templates_bp.get(
    "/<uuid:template_id>"
)
@limiter.limit("60 per minute")
def detail(
    template_id: uuid.UUID,
):

    template = _get_template(
        template_id
    )

    return _render(

        "email_templates/detail.html",

        template=template,

        action_form=TemplateActionForm(),

        preview_form=TemplatePreviewForm(
            data={
                "variables": json.dumps(
                    {
                        key: ""
                        for key in template.variables
                    },
                    indent=4,
                )
            }
        ),

        rendered=None,

    )


# ---------------------------
# Edit template
# ---------------------------

@templates_bp.route(
    "/<uuid:template_id>/edit",
    methods=["GET", "POST"],
)
@limiter.limit(
    "10 per minute",
    methods=["POST"],
)
def edit(
    template_id: uuid.UUID,
):

    template = _get_template(
        template_id
    )

    form = EmailTemplateForm(
        obj=template
    )

    if form.validate_on_submit():

        try:

            TemplateService.update_template(
                _get_user_id(),
                template_id,
                _form_values(form),
            )

            _flash_success(
                "updated"
            )

            return redirect(
                url_for(
                    "templates.detail",
                    template_id=template_id,
                ),
                code=303,
            )

        except TemplateError as error:

            _flash_error(
                str(error)
            )

    return _render(

        "email_templates/edit.html",

        form=form,

        template=template,

    )


# ---------------------------
# Duplicate template
# ---------------------------

@templates_bp.post(
    "/<uuid:template_id>/duplicate"
)
@limiter.limit("5 per minute")
def duplicate(
    template_id: uuid.UUID,
):

    form = TemplateActionForm()

    if not form.validate_on_submit():

        abort(400)

    try:

        template = (
            TemplateService.duplicate_template(
                _get_user_id(),
                template_id,
            )
        )

        _flash_success(
            "duplicated"
        )

        return redirect(
            url_for(
                "templates.edit",
                template_id=template.id,
            ),
            code=303,
        )

    except TemplateError as error:

        _flash_error(
            str(error)
        )

    return redirect(
        url_for("templates.index"),
        code=303,
    )


# ---------------------------
# Delete template
# ---------------------------

@templates_bp.post(
    "/<uuid:template_id>/delete"
)
@limiter.limit("5 per minute")
def delete(
    template_id: uuid.UUID,
):

    form = TemplateActionForm()

    if not form.validate_on_submit():

        abort(400)

    try:

        TemplateService.delete_template(
            _get_user_id(),
            template_id,
        )

        _flash_success(
            "deleted"
        )

    except TemplateError as error:

        _flash_error(
            str(error)
        )

    return redirect(
        url_for("templates.index"),
        code=303,
    )


# ---------------------------
# Render template preview
# ---------------------------

@templates_bp.post(
    "/<uuid:template_id>/preview"
)
@limiter.limit("20 per minute")
def preview(
    template_id: uuid.UUID,
):

    template = _get_template(
        template_id
    )

    form = TemplatePreviewForm()

    rendered = None

    if form.validate_on_submit():

        try:

            variables = json.loads(
                form.variables.data
            )

            rendered = TemplateRenderService.render(

                subject=template.subject,

                body=template.body,

                body_format=template.body_format,

                values=variables,

            )

        except (
            ValueError,
            RecursionError,
        ):

            _flash_error(
                "invalid_variables"
            )

        except TemplateRenderError as error:

            _flash_error(
                str(error)
            )

    return _render(

        "email_templates/detail.html",

        template=template,

        action_form=TemplateActionForm(),

        preview_form=form,

        rendered=rendered,

    )


# ---------------------------
# Database error handling
# ---------------------------

@templates_bp.errorhandler(
    SQLAlchemyError
)
def handle_database_error(error):

    db.session.rollback()

    current_app.logger.error(
        "Template database operation failed"
    )

    return (
        "",
        503,
    )


# ---------------------------
# Response security
# ---------------------------

@templates_bp.after_request
def protect_response(response):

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