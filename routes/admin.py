from __future__ import annotations

import uuid

from datetime import timedelta

import click

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from flask_login import logout_user

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from extensions import db, limiter

from decorators.admin_required import (
    admin_required,
    admin_role_required,
)

from forms.admin import (
    AdminActionForm,
    AdminMFAForm,
    AdminRoleForm,
    AdminStatusForm,
    AdminQuotaForm,
)

from models.user import User, utc_now

from repositories.admin_audit_repository import (
    AdminAuditRepository,
)

from repositories.session_repository import (
    SessionRepository,
)

from services.admin_service import (
    AdminService,
    AdminError,
)

from services.admin_translation_service import (
    AdminTranslationService,
)

from services.admin_mfa_service import (
    AdminMFAService,
    AdminMFAError,
)

from services.admin_audit_service import (
    AdminAuditService,
)


# ---------------------------
# Administrator blueprint
# ---------------------------

admin_bp = Blueprint(

    "admin",

    __name__,

    url_prefix="/admin",

)


# ---------------------------
# Administrator rendering
# ---------------------------

def _render(
    template: str,
    *,
    active_menu: str = "dashboard",
    admin_authorized: bool = True,
    **context,
):

    locale, translations = (
        AdminTranslationService.get()
    )

    return render_template(

        template,

        admin_locale=locale,

        admin_text=translations,

        admin_actor=g.admin_actor,

        admin_authorized=admin_authorized,

        active_menu=active_menu,

        logout_form=AdminActionForm(),

        language_form=AdminActionForm(),

        **context,

    )


# ---------------------------
# Administrator messages
# ---------------------------

def _flash(
    code: str,
    category: str = "error",
) -> None:

    _, translations = (
        AdminTranslationService.get()
    )

    messages = translations["messages"]

    flash(

        messages.get(
            code,
            messages["operation_failed"],
        ),

        category,

    )


# ---------------------------
# Administrator MFA
# ---------------------------

@admin_bp.route(
    "/mfa",
    methods=["GET", "POST"],
)
@limiter.limit(
    "10 per minute",
    methods=["POST"],
)
@admin_role_required
def mfa():

    actor = g.admin_actor

    item = g.admin_session

    configured = bool(
        actor.admin_totp_secret
    )

    try:

        AdminMFAService.cipher()

    except AdminMFAError:

        configured = False

    if (
        configured
        and AdminMFAService.session_valid(
            item
        )
    ):

        return redirect(
            url_for("admin.index")
        )

    form = AdminMFAForm()

    if request.method == "POST":

        if not configured:

            _flash("mfa_not_configured")

        elif not form.validate_on_submit():

            _flash("mfa_invalid")

        else:

            try:

                AdminMFAService.verify(

                    actor,

                    item,

                    form.code.data,

                )

            except AdminMFAError as error:

                _flash(
                    str(error)
                )

            else:

                return redirect(

                    url_for("admin.index"),

                    code=303,

                )

        # Commit failed-attempt counters through
        # the administrator decorator.

        return redirect(

            url_for("admin.mfa"),

            code=303,

        )

    return _render(

        "admin/mfa.html",

        admin_authorized=False,

        active_menu="",

        form=form,

        configured=configured,

    )


# ---------------------------
# Administrator dashboard
# ---------------------------

@admin_bp.get("")
@admin_bp.get("/")
@limiter.limit("30 per minute")
@admin_required
def index():

    dashboard = AdminService.get_dashboard()

    return _render(

        "admin/dashboard.html",

        dashboard=dashboard,

        chart_max=max(

            1,

            max(

                (
                    item["sent"]
                    for item in dashboard["activity"]
                ),

                default=0,

            ),

        ),

    )


# ---------------------------
# Administrator user list
# ---------------------------

@admin_bp.get("/users")
@limiter.limit("30 per minute")
@admin_required
def users():

    query = request.args.get(
        "q",
        "",
    )[:120]

    role = request.args.get(
        "role",
        "",
    )

    status = request.args.get(
        "status",
        "",
    )

    if role not in (
        "",
        "user",
        "admin",
        "super_admin",
    ):

        role = ""

    if status not in (
        "",
        "active",
        "inactive",
    ):

        status = ""

    page = request.args.get(

        "page",

        1,

        type=int,

    )

    result = AdminService.get_users(

        query=query,

        role=role,

        status=status,

        page=page,

    )

    return _render(

        "admin/users.html",

        active_menu="users",

        result=result,

        query=query,

        role=role,

        status=status,

    )


# ---------------------------
# Administrator user details
# ---------------------------

@admin_bp.get("/users/<uuid:user_id>")
@limiter.limit("30 per minute")
@admin_required
def user_detail(
    user_id: uuid.UUID,
):

    detail = AdminService.get_user(
        user_id
    )

    target = detail["user"]

    return _render(

        "admin/user_detail.html",

        active_menu="users",

        detail=detail,

        can_manage=AdminService.can_manage(
            g.admin_actor,
            target,
        ),

        status_form=AdminStatusForm(),

        role_form=AdminRoleForm(
            role=target.role
        ),

        can_manage_quota=AdminService.can_manage_quota(

            g.admin_actor,

            target,

        ),

        quota_form=AdminQuotaForm(

            daily_limit=detail["quota"][
                "daily_limit"
            ],

            monthly_limit=detail["quota"][
                "monthly_limit"
            ],

        ),

    )


# ---------------------------
# Activate or suspend user
# ---------------------------

@admin_bp.post(
    "/users/<uuid:user_id>/status"
)
@limiter.limit("10 per minute")
@admin_required
def update_status(
    user_id: uuid.UUID,
):

    form = AdminStatusForm()

    if not form.validate_on_submit():

        abort(400)

    AdminService.set_active(

        actor=g.admin_actor,

        user_id=user_id,

        active=(
            form.status.data == "active"
        ),

    )

    _flash(

        "status_updated",

        "success",

    )

    return redirect(

        url_for(
            "admin.user_detail",
            user_id=user_id,
        ),

        code=303,

    )


# ---------------------------
# Update account role
# ---------------------------

@admin_bp.post(
    "/users/<uuid:user_id>/role"
)
@limiter.limit("5 per minute")
@admin_required
def update_role(
    user_id: uuid.UUID,
):

    if not g.admin_actor.is_super_admin:

        abort(403)

    form = AdminRoleForm()

    if not form.validate_on_submit():

        abort(400)

    try:

        AdminService.set_role(

            actor=g.admin_actor,

            user_id=user_id,

            role=form.role.data,

        )

    except AdminError as error:

        _flash(
            str(error)
        )

    else:

        _flash(

            "role_updated",

            "success",

        )

    return redirect(

        url_for(
            "admin.user_detail",
            user_id=user_id,
        ),

        code=303,

    )

# ---------------------------
# Administrator quota dashboard
# ---------------------------

@admin_bp.get("/quotas")
@limiter.limit("30 per minute")
@admin_required
def quotas():

    query = request.args.get(
        "q",
        "",
    )[:120]

    page = request.args.get(

        "page",

        1,

        type=int,

    )

    result = AdminService.get_users(

        query=query,

        role="",

        status="",

        page=page,

    )

    return _render(

        "admin/quotas.html",

        active_menu="quotas",

        result=result,

        query=query,

    )


# ---------------------------
# Update customer email quota
# ---------------------------

@admin_bp.post("/users/<uuid:user_id>/quota")
@limiter.limit("10 per minute")
@admin_required
def update_quota(
    user_id: uuid.UUID,
):

    if not g.admin_actor.is_super_admin:

        abort(403)

    form = AdminQuotaForm()

    if not form.validate_on_submit():

        _flash(
            "invalid_quota"
        )

        return redirect(

            url_for(

                "admin.user_detail",

                user_id=user_id,

            ) + "#quota",

            code=303,

        )

    # ---------------------------
    # Validate quota values
    # ---------------------------

    daily_limit = form.daily_limit.data

    monthly_limit = form.monthly_limit.data

    if (
        not isinstance(daily_limit, int)
        or not isinstance(monthly_limit, int)
    ):

        _flash("invalid_quota")

        return redirect(

            url_for(
                "admin.user_detail",
                user_id=user_id,
            ) + "#quota",

            code=303,

        )

    # ---------------------------
    # Update user quotas
    # ---------------------------

    try:

        AdminService.set_quota(

            actor=g.admin_actor,

            user_id=user_id,

            daily_limit=daily_limit,

            monthly_limit=monthly_limit,

        )

    except AdminError as error:

        _flash(
            str(error)
        )

    else:

        _flash(

            "quota_updated",

            "success",

        )

    return redirect(

        url_for(

            "admin.user_detail",

            user_id=user_id,

        ) + "#quota",

        code=303,

    )
# ---------------------------
# Change administrator language
# ---------------------------

@admin_bp.post("/language/<locale>")
@admin_role_required
def language(locale: str):

    form = AdminActionForm()

    if not form.validate_on_submit():

        abort(400)

    if locale not in (
        "fr",
        "en",
    ):

        abort(404)

    session["lang"] = locale

    return redirect(

        url_for("admin.index"),

        code=303,

    )


# ---------------------------
# Administrator logout
# ---------------------------

@admin_bp.post("/logout")
@admin_role_required
def logout():

    form = AdminActionForm()

    if not form.validate_on_submit():

        abort(400)

    g.admin_session.revoked_at = utc_now()

    AdminAuditService.record(

        actor_id=g.admin_actor.id,

        target_id=g.admin_actor.id,

        action="admin_logout",

    )

    logout_user()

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
# Administrator response security
# ---------------------------

@admin_bp.after_request
def protect_response(response):

    response.headers["Cache-Control"] = (
        "no-store, private"
    )

    response.headers["Pragma"] = (
        "no-cache"
    )

    response.headers["Referrer-Policy"] = (
        "no-referrer"
    )

    response.headers["X-Frame-Options"] = (
        "DENY"
    )

    response.headers["X-Robots-Tag"] = (
        "noindex, nofollow"
    )

    response.headers["Content-Security-Policy"] = (

        "default-src 'self'; "

        "script-src 'self'; "

        "style-src 'self'; "

        "img-src 'self' data:; "

        "frame-ancestors 'none'; "

        "base-uri 'self'; "

        "object-src 'none'; "

        "form-action 'self'"

    )

    return response


# ---------------------------
# Secure TOTP provisioning CLI
# ---------------------------

@admin_bp.cli.command("provision")
@click.option(
    "--email",
    prompt=True,
)
@click.option(
    "--role",
    type=click.Choice(
        ["admin", "super_admin"]
    ),
    default="admin",
)
def provision(email: str, role: str):

    if current_app.config.get(
        "PREVIEW_ONLY"
    ):

        raise click.ClickException(
            "Preview mode is not supported."
        )

    try:

        # Serialize provisioning operations
        # in PostgreSQL.

        db.session.execute(

            select(
                db.func.pg_advisory_xact_lock(
                    764231901
                )
            )

        )

        user = db.session.scalar(

            select(User)

            .where(
                User.email == email.strip().lower()
            )

            .with_for_update()

        )

        if user is None or not (

            user.is_active

            and user.is_email_verified

        ):

            raise click.ClickException(
                "An active verified account is required."
            )

        if user.admin_totp_secret:

            raise click.ClickException(
                "TOTP is already configured."
            )

        if role == "super_admin":

            existing = db.session.scalar(

                select(User.id)

                .where(
                    User.role == "super_admin"
                )

                .limit(1)

            )

            if (
                existing is not None
                and existing != user.id
            ):

                raise click.ClickException(
                    "A super administrator already exists."
                )

        elif user.role != "admin":

            raise click.ClickException(
                "Assign the admin role first."
            )

        secret, encrypted = (
            AdminMFAService.generate_secret()
        )

        previous = user.role

        user.role = role

        user.admin_totp_secret = encrypted

        user.admin_totp_last_counter = None

        user.admin_mfa_failures = 0

        user.admin_mfa_window_at = None

        SessionRepository.revoke_all(
            user.id
        )

        AdminAuditService.record(

            actor_id=user.id,

            target_id=user.id,

            action="admin_provisioned",

            before_value=previous,

            after_value=role,

        )

        db.session.commit()

    except (
        SQLAlchemyError,
        AdminMFAError,
    ):

        db.session.rollback()

        raise click.ClickException(
            "Administrator provisioning failed."
        ) from None

    except Exception:

        db.session.rollback()

        raise

    click.echo(
        "Administrator provisioning successful."
    )

    click.echo(
        "Enter this secret in your authenticator."
    )

    click.echo(
        "Keep it private. It is displayed only once."
    )

    click.echo(secret)


# ---------------------------
# Audit retention CLI
# ---------------------------

@admin_bp.cli.command("purge-audit")
@click.option(
    "--days",
    type=click.IntRange(
        min=90,
        max=3650,
    ),
    default=90,
)
@click.confirmation_option(
    prompt="Permanently delete expired audit events?"
)
def purge_audit(days: int):

    try:

        deleted = AdminAuditRepository.cleanup(

            utc_now() - timedelta(
                days=days
            )

        )

        db.session.commit()

    except SQLAlchemyError:

        db.session.rollback()

        raise click.ClickException(
            "Audit cleanup failed."
        ) from None

    click.echo(
        f"Deleted audit events: {deleted}"
    )