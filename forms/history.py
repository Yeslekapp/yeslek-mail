from __future__ import annotations

from wtforms import (
    Form,
    StringField,
    SelectField,
    DateField,
)

from wtforms.validators import (
    Optional,
    Length,
)


# ---------------------------
# History filter form
# ---------------------------

class HistoryFilterForm(Form):

    # ---------------------------
    # Search
    # ---------------------------

    search = StringField(
        validators=[
            Optional(),
            Length(
                max=254,
                message="invalid_search",
            ),
        ],
    )

    # ---------------------------
    # Email status
    # ---------------------------

    status = SelectField(
        choices=[
            ("", "all_statuses"),
            ("queued", "queued"),
            ("sending", "sending"),
            ("sent", "sent"),
            ("delivered", "delivered"),
            ("failed", "failed"),
            ("bounced", "bounced"),
            ("uncertain", "uncertain"),
        ],
        default="",
        validators=[
            Optional(),
        ],
    )

    # ---------------------------
    # Email source
    # ---------------------------

    source = SelectField(
        choices=[
            ("", "all_sources"),
            ("web", "web"),
            ("api", "api"),
        ],
        default="",
        validators=[
            Optional(),
        ],
    )

    # ---------------------------
    # Date filters
    # ---------------------------

    date_from = DateField(
        format="%Y-%m-%d",
        validators=[
            Optional(),
        ],
    )

    date_to = DateField(
        format="%Y-%m-%d",
        validators=[
            Optional(),
        ],
    )

    # ---------------------------
    # Page size
    # ---------------------------

    per_page = SelectField(
        coerce=int,
        choices=[
            (10, "10"),
            (25, "25"),
            (50, "50"),
            (100, "100"),
        ],
        default=25,
    )