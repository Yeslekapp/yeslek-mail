from __future__ import annotations

import io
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
    send_file,
    session,
    url_for,
)

from flask_login import current_user

from sqlalchemy.exc import SQLAlchemyError

from extensions import db, limiter

from forms.contact import (
    ContactForm,
    ContactActionForm,
    ContactImportForm,
    ContactMembershipForm,
)

from repositories.contact_repository import ContactRepository

from repositories.contact_list_repository import (
    ContactListRepository,
)

from services.contact_service import ContactService, ContactError

from services.contact_list_service import ContactListService

from services.contact_import_service import ContactImportService

from services.contact_export_service import ContactExportService


# ---------------------------
# Contacts blueprint
# ---------------------------

contacts_bp = Blueprint(
    "contacts",
    __name__,
    url_prefix="/contacts",
)


# ---------------------------
# Shared route protection
# ---------------------------

def is_preview():

    return bool(
        current_app.config.get("PREVIEW_ONLY")
    )


def protect_contacts():

    if is_preview():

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

        if not session.get("preview_verified"):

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


contacts_bp.before_request(protect_contacts)


# ---------------------------
# Shared rendering
# ---------------------------

def get_user_id():

    try:

        return uuid.UUID(str(current_user.get_id()))

    except (ValueError, TypeError, AttributeError):

        abort(401)


def translations():

    locale = session.get(
        "lang",
        current_app.config.get("DEFAULT_LANGUAGE", "fr"),
    )

    if locale not in ("fr", "en"):

        locale = "fr"

    path = (
        Path(current_app.root_path)
        / "l10n"
        / f"{locale}.json"
    )

    with path.open(encoding="utf-8") as file:

        return locale, json.load(file)


def render_contacts(template_name, **context):

    locale, data = translations()

    preview = is_preview()

    account = (
        "A"
        if preview
        else (
            getattr(current_user, "full_name", "")
            or getattr(current_user, "email", "")
            or "A"
        )
    )

    return render_template(
        template_name,
        dashboard_locale=locale,
        dashboard_text=data["dashboard"],
        contact_text=data["contacts"],
        active_menu="contacts",
        preview_mode=preview,
        is_preview=preview,
        home_url=url_for(
            "dashboard.preview"
            if preview
            else "dashboard.index"
        ),
        account_initial=account.strip()[:1].upper() or "A",
        **context,
    )


def notify(code, category="success", **values):

    _, data = translations()

    text = data["contacts"]

    if category == "error":

        message = text["errors"].get(
            code,
            text["errors"]["operation_failed"],
        )

    else:

        message = text[code]

    flash(message.format(**values), category)


def get_contact(contact_id):

    if is_preview():

        for contact in ContactService.preview_contacts():

            if contact.id == contact_id:

                return contact

        abort(404)

    try:

        return ContactService.get(
            get_user_id(),
            contact_id,
        )

    except ContactError:

        abort(404)


def form_values(form):

    return {
        "email": form.email.data,
        "first_name": form.first_name.data,
        "last_name": form.last_name.data,
        "phone": form.phone.data,
        "consent_status": form.consent_status.data,
        "consent_source": form.consent_source.data,
    }


# ---------------------------
# Contacts index
# ---------------------------

@contacts_bp.get("")
@contacts_bp.get("/")
@limiter.limit("60 per minute")
def index():

    search = request.args.get("search", "").strip()
    status = request.args.get("status", "")
    page = request.args.get("page", 1, type=int)

    if (
        len(search) > 120
        or not 1 <= page <= 1000
        or status not in ContactService.STATUSES | {""}
    ):

        abort(400)

    per_page = 25

    if is_preview():

        all_contacts = ContactService.preview_contacts()

        stats = {
            "total": len(all_contacts),
            "subscribed": sum(
                c.consent_status == "subscribed"
                for c in all_contacts
            ),
        }

        contacts = [
            c for c in all_contacts
            if search.casefold() in (
                c.full_name + " " + c.email
            ).casefold()
            and (
                not status
                or c.consent_status == status
            )
        ]

        total = len(contacts)

        contacts = contacts[
            (page - 1) * per_page:page * per_page
        ]

        lists_count = len(
            ContactListService.preview_lists()
        )

    else:

        user_id = get_user_id()

        contacts, total = ContactRepository.list_by_user(
            user_id,
            search=search,
            status=status,
            page=page,
            per_page=per_page,
        )

        stats = ContactRepository.statistics(user_id)

        lists_count = ContactListRepository.count_by_user(
            user_id
        )

    pages = max(1, ceil(total / per_page))

    if page > pages:

        return redirect(
            url_for(
                "contacts.index",
                page=pages,
                search=search,
                status=status,
            )
        )

    return render_contacts(
        "contacts/index.html",
        contacts=contacts,
        stats=stats,
        lists_count=lists_count,
        total=total,
        page=page,
        pages=pages,
        search=search,
        status=status,
    )


# ---------------------------
# Create contact
# ---------------------------

@contacts_bp.route("/create", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def create():

    form = ContactForm()

    if form.validate_on_submit():

        try:

            contact = ContactService.create(
                get_user_id(),
                form_values(form),
            )

            notify("created")

            return redirect(
                url_for(
                    "contacts.detail",
                    contact_id=contact.id,
                ),
                code=303,
            )

        except ContactError as error:

            notify(str(error), "error")

    return render_contacts(
        "contacts/create.html",
        form=form,
    )


# ---------------------------
# Contact detail
# ---------------------------

@contacts_bp.get("/<uuid:contact_id>")
def detail(contact_id):

    contact = get_contact(contact_id)

    if is_preview():

        lists = ContactListService.preview_lists()

        memberships = lists[:1]

    else:

        user_id = get_user_id()

        lists = ContactListRepository.list_by_user(user_id)

        memberships = ContactListRepository.get_contact_lists(
            user_id,
            contact_id,
        )

    return render_contacts(
        "contacts/detail.html",
        contact=contact,
        lists=lists,
        membership_ids={item.id for item in memberships},
        action_form=ContactActionForm(),
        membership_form=ContactMembershipForm(),
    )


# ---------------------------
# Edit contact
# ---------------------------

@contacts_bp.route(
    "/<uuid:contact_id>/edit",
    methods=["GET", "POST"],
)
@limiter.limit("10 per minute", methods=["POST"])
def edit(contact_id):

    contact = get_contact(contact_id)

    form = ContactForm(obj=contact)

    if form.validate_on_submit():

        try:

            ContactService.update(
                get_user_id(),
                contact_id,
                form_values(form),
            )

            notify("updated")

            return redirect(
                url_for(
                    "contacts.detail",
                    contact_id=contact_id,
                ),
                code=303,
            )

        except ContactError as error:

            notify(str(error), "error")

    return render_contacts(
        "contacts/edit.html",
        contact=contact,
        form=form,
    )


# ---------------------------
# Delete contact
# ---------------------------

@contacts_bp.post("/<uuid:contact_id>/delete")
@limiter.limit("10 per minute")
def delete(contact_id):

    form = ContactActionForm()

    if not form.validate_on_submit():

        abort(400)

    try:

        ContactService.delete(
            get_user_id(),
            contact_id,
        )

        notify("deleted")

    except ContactError as error:

        notify(str(error), "error")

    return redirect(
        url_for("contacts.index"),
        code=303,
    )


# ---------------------------
# Manage membership
# ---------------------------

@contacts_bp.post("/<uuid:contact_id>/membership")
@limiter.limit("30 per minute")
def membership(contact_id):

    form = ContactMembershipForm()

    if not form.validate_on_submit():

        abort(400)

    try:

        list_id = uuid.UUID(form.list_id.data)

    except ValueError:

        abort(400)

    if form.operation.data not in ("add", "remove"):

        abort(400)

    try:

        ContactListService.set_membership(
            get_user_id(),
            contact_id,
            list_id,
            enabled=form.operation.data == "add",
        )

        notify("updated")

    except ContactError as error:

        notify(str(error), "error")

    return redirect(
        url_for(
            "contacts.detail",
            contact_id=contact_id,
        ),
        code=303,
    )


# ---------------------------
# Import CSV
# ---------------------------

@contacts_bp.route("/import", methods=["GET", "POST"])
@limiter.limit("3 per minute", methods=["POST"])
def import_contacts():

    form = ContactImportForm()

    if form.validate_on_submit():

        try:

            result = ContactImportService.import_csv(
                get_user_id(),
                form.file.data,
            )

            notify("import_success", **result)

            return redirect(
                url_for("contacts.index"),
                code=303,
            )

        except ContactError as error:

            notify(str(error), "error")

    return render_contacts(
        "contacts/import.html",
        form=form,
    )


# ---------------------------
# Export CSV
# ---------------------------

@contacts_bp.get("/export")
@limiter.limit("3 per minute")
def export_contacts():

    if is_preview():

        abort(403)

    content = ContactExportService.export_csv(
        get_user_id()
    )

    return send_file(
        io.BytesIO(content),
        mimetype="text/csv",
        as_attachment=True,
        download_name="yeslek-contacts.csv",
        max_age=0,
    )


# ---------------------------
# Response security
# ---------------------------

def protect_response(response):

    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


contacts_bp.after_request(protect_response)


def handle_database_error(error):

    db.session.rollback()

    current_app.logger.error(
        "Contacts database operation failed"
    )

    return "", 503


contacts_bp.errorhandler(SQLAlchemyError)(
    handle_database_error
)