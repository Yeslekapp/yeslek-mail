from __future__ import annotations

from math import ceil

from flask import (
    Blueprint,
    abort,
    redirect,
    request,
    url_for,
)

from sqlalchemy.exc import SQLAlchemyError

from extensions import limiter

from forms.contact import ContactActionForm
from forms.contact_list import ContactListForm

from repositories.contact_repository import ContactRepository

from repositories.contact_list_repository import (
    ContactListRepository,
)

from services.contact_service import ContactError, ContactService

from services.contact_list_service import ContactListService

from routes.contacts import (
    protect_contacts,
    protect_response,
    handle_database_error,
    get_user_id,
    is_preview,
    render_contacts,
    notify,
)


# ---------------------------
# Contact lists blueprint
# ---------------------------

contact_lists_bp = Blueprint(
    "contact_lists",
    __name__,
    url_prefix="/contacts/lists",
)

contact_lists_bp.before_request(protect_contacts)

contact_lists_bp.after_request(protect_response)

contact_lists_bp.errorhandler(SQLAlchemyError)(
    handle_database_error
)


def get_list(list_id):

    if is_preview():

        for item in ContactListService.preview_lists():

            if item.id == list_id:

                return item

        abort(404)

    try:

        return ContactListService.get(
            get_user_id(),
            list_id,
        )

    except ContactError:

        abort(404)


def form_values(form):

    return {
        "name": form.name.data,
        "description": form.description.data,
    }


# ---------------------------
# Lists index
# ---------------------------

@contact_lists_bp.get("")
@contact_lists_bp.get("/")
def index():

    if is_preview():

        lists = ContactListService.preview_lists()

        counts = {
            item.id: 2 for item in lists
        }

    else:

        user_id = get_user_id()

        lists = ContactListRepository.list_by_user(
            user_id
        )

        counts = {
            item.id: ContactListRepository.count_members(
                user_id,
                item.id,
            )
            for item in lists
        }

    return render_contacts(
        "contacts/lists/index.html",
        lists=lists,
        counts=counts,
    )


# ---------------------------
# Create list
# ---------------------------

@contact_lists_bp.route(
    "/create",
    methods=["GET", "POST"],
)
@limiter.limit("5 per minute", methods=["POST"])
def create():

    form = ContactListForm()

    if form.validate_on_submit():

        try:

            item = ContactListService.create(
                get_user_id(),
                form_values(form),
            )

            notify("created")

            return redirect(
                url_for(
                    "contact_lists.detail",
                    list_id=item.id,
                ),
                code=303,
            )

        except ContactError as error:

            notify(str(error), "error")

    return render_contacts(
        "contacts/lists/create.html",
        form=form,
    )


# ---------------------------
# List detail
# ---------------------------

@contact_lists_bp.get("/<uuid:list_id>")
def detail(list_id):

    item = get_list(list_id)

    page = request.args.get("page", 1, type=int)

    if not 1 <= page <= 1000:

        abort(400)

    if is_preview():

        contacts = ContactService.preview_contacts()[:2]
        total = len(contacts)

    else:

        contacts, total = ContactRepository.list_by_user(
            get_user_id(),
            list_id=list_id,
            page=page,
            per_page=25,
        )

    pages = max(1, ceil(total / 25))

    return render_contacts(
        "contacts/lists/detail.html",
        item=item,
        contacts=contacts,
        total=total,
        page=page,
        pages=pages,
        action_form=ContactActionForm(),
    )


# ---------------------------
# Edit list
# ---------------------------

@contact_lists_bp.route(
    "/<uuid:list_id>/edit",
    methods=["GET", "POST"],
)
@limiter.limit("5 per minute", methods=["POST"])
def edit(list_id):

    item = get_list(list_id)

    form = ContactListForm(obj=item)

    if form.validate_on_submit():

        try:

            ContactListService.update(
                get_user_id(),
                list_id,
                form_values(form),
            )

            notify("updated")

            return redirect(
                url_for(
                    "contact_lists.detail",
                    list_id=list_id,
                ),
                code=303,
            )

        except ContactError as error:

            notify(str(error), "error")

    return render_contacts(
        "contacts/lists/edit.html",
        item=item,
        form=form,
    )


# ---------------------------
# Delete list
# ---------------------------

@contact_lists_bp.post("/<uuid:list_id>/delete")
@limiter.limit("5 per minute")
def delete(list_id):

    form = ContactActionForm()

    if not form.validate_on_submit():

        abort(400)

    try:

        ContactListService.delete(
            get_user_id(),
            list_id,
        )

        notify("deleted")

    except ContactError as error:

        notify(str(error), "error")

    return redirect(
        url_for("contact_lists.index"),
        code=303,
    )
