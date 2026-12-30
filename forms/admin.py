from __future__ import annotations

from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    SelectField,
    IntegerField,
)

from wtforms.validators import (
    InputRequired,
    Length,
    Regexp,
)

from wtforms.validators import (
    InputRequired,
    Length,
    Regexp,
    NumberRange,
)
# ---------------------------
# Administrator MFA form
# ---------------------------

class AdminMFAForm(FlaskForm):

    code = StringField(

        validators=[

            InputRequired(),

            Length(
                min=6,
                max=6,
            ),

            Regexp(
                r"^[0-9]{6}$"
            ),

        ],

    )


# ---------------------------
# Administrator account status
# ---------------------------

class AdminStatusForm(FlaskForm):

    status = SelectField(

        choices=[

            ("active", "active"),

            ("inactive", "inactive"),

        ],

        validators=[
            InputRequired(),
        ],

    )


# ---------------------------
# Administrator role form
# ---------------------------

class AdminRoleForm(FlaskForm):

    role = SelectField(

        choices=[

            ("user", "user"),

            ("admin", "admin"),

        ],

        validators=[
            InputRequired(),
        ],

    )


# ---------------------------
# Administrator CSRF form
# ---------------------------

class AdminActionForm(FlaskForm):

    pass


# ---------------------------
# Administrator quota form
# ---------------------------

class AdminQuotaForm(FlaskForm):

    daily_limit = IntegerField(

        validators=[

            InputRequired(),

            NumberRange(
                min=0,
                max=1_000_000,
            ),

        ],

    )

    monthly_limit = IntegerField(

        validators=[

            InputRequired(),

            NumberRange(
                min=0,
                max=30_000_000,
            ),

        ],

    )