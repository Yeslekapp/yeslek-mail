from __future__ import annotations

from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    SelectField,
    SubmitField,
)

from wtforms.validators import (
    DataRequired,
    Length,
)


# ---------------------------
# Create API key form
# ---------------------------

class APIKeyForm(FlaskForm):

    name = StringField(

        validators=[

            DataRequired(
                message="name_required",
            ),

            Length(
                max=100,
                message="invalid_name",
            ),

        ],

    )

    scope = SelectField(

        choices=[

            ("emails:send", "scope_send"),

            ("emails:read", "scope_read"),

            ("emails:all", "scope_all"),

        ],

        default="emails:send",

        validators=[

            DataRequired(
                message="invalid_scope",
            ),

        ],

    )

    expiration_days = SelectField(

        choices=[

            (30, "days_30"),

            (90, "days_90"),

            (180, "days_180"),

            (365, "days_365"),

        ],

        coerce=int,

        default=90,

        validators=[

            DataRequired(
                message="invalid_expiration",
            ),

        ],

    )

    submit = SubmitField()


# ---------------------------
# Revoke API key form
# ---------------------------

class RevokeAPIKeyForm(FlaskForm):

    submit = SubmitField()